"""Tests for repo_profile.py (a repository profile checked in a container), screen.py (candidate inventory, replays,
fairness cases and verdicts) and check_task.py's instruction and profile notices. Container runs go through a fake
engine whose "container" is a local folder, so no container engine is needed; they need git and pytest.
Run: python3 -m unittest discover -s tests"""

from __future__ import annotations

import contextlib
import getpass
import importlib.util
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import tomllib
import unittest
import unittest.mock
from argparse import Namespace
from pathlib import Path

from helpers import TEMPLATE, Repo
from test_coding_evals import CALC, fill_task, have_pytest, make_bundle, make_source_repo, sh


def load(name: str):
    sys.path.insert(0, str(TEMPLATE / "bin"))
    spec = importlib.util.spec_from_file_location(f"relai_{name}", TEMPLATE / "bin" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeEngine:
    """Runs "container" commands on this machine: the workspace is a real folder, and an image is a copy of it."""

    cli = "fake"

    def __init__(self, workspace: Path, store: Path):
        self.workspace, self.store, self.networks, self.removed_images = workspace, store, [], []

    def start(self, image, cpus=None, memory_mb=None, network=False, env=None):
        self.networks.append(network)
        shutil.rmtree(self.workspace, ignore_errors=True)
        saved = self.store / image.replace(":", "_")
        if saved.is_dir():
            shutil.copytree(saved, self.workspace, symlinks=True)
        return "container"

    def copy(self, name, source, dest):
        skip = shutil.ignore_patterns(".git") if (Path(dest) / ".git").exists() else None
        shutil.copytree(source, dest, symlinks=True, dirs_exist_ok=True, ignore=skip)

    def run(self, name, script, user="root", workdir=None, timeout=None):
        try:
            ran = subprocess.run(["bash", "-c", script], cwd=workdir, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return None, "timed out"
        return ran.returncode, ran.stdout + ran.stderr

    def commit(self, name, tag):
        shutil.copytree(self.workspace, self.store / tag.replace(":", "_"), symlinks=True)

    def remove(self, name):
        pass

    base_id = "sha256:one"

    def image_id(self, tag):
        return self.base_id

    def has_image(self, tag):
        return (self.store / tag.replace(":", "_")).is_dir() and tag not in self.removed_images

    def remove_image(self, tag):
        self.removed_images.append(tag)


class ScreeningTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="relai-screen-test-"))
        self.src = make_source_repo(self.tmp)
        self.project = Repo()
        self.project.write("relai/relai.toml", f'[coding_evals]\nrepos = {{ calc = "{self.src["repo"]}" }}\n')
        self.workspace = self.tmp / "container" / "app"
        self.engine = FakeEngine(self.workspace, self.tmp / "images")
        self.screen = load("screen")
        self.repo_profile = load("repo_profile")
        self.screen.find_engine = lambda requested: self.engine
        self.repo_profile.find_engine = lambda requested: self.engine

    def tearDown(self) -> None:
        self.project.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def profile(self, extra: str = "") -> None:
        python = f"{sys.executable} -m pytest -q -p no:cacheprovider"
        self.project.write("relai/repos/calc/profile.toml", "\n".join([
            'image = "python:3.12-bookworm"', f'workspace = "{self.workspace}"', f'user = "{getpass.getuser()}"',
            'install = "touch installed.marker"', 'test_globs = ["tests/**"]', f'replay = "{python} {{tests}}"',
            extra, ""]))

    def run_screen(self, *args: str) -> subprocess.CompletedProcess:
        return self.project.run("screen.py", "calc", *args)

    def record(self) -> dict:
        return json.loads((self.project.relai / "records" / "eval" / "screening" / "calc.json").read_text())

    def attempt(self, body: str) -> str:
        sh(self.src["repo"], "git", "checkout", "-q", "-b", f"attempt-{len(body)}", self.src["start"])
        (self.src["repo"] / "calc.py").write_text(CALC.replace("    return sum(values) / len(values)\n", body))
        sh(self.src["repo"], "git", "commit", "-qam", "An earlier attempt")
        sha = sh(self.src["repo"], "git", "rev-parse", "HEAD")
        sh(self.src["repo"], "git", "checkout", "-q", "main")
        return sha

    def test_inventory_keeps_changes_with_tests_and_other_files_and_adds_each_once(self):
        before = sh(self.src["repo"], "git", "status", "--porcelain")
        ran = self.run_screen("inventory")
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertIn("scanned 2 changes on main, added 1 candidates", ran.stdout)
        self.assertIn("skipped 1 with no test change", ran.stdout)
        [candidate] = self.record()["candidates"]
        self.assertEqual((candidate["id"], candidate["ref"], candidate["start"], candidate["fix"]),
                         ("pr-12", "#12", self.src["start"], self.src["fix"]))
        self.assertEqual((candidate["tests"], candidate["sources"], candidate["state"]),
                         (["tests/test_mean.py"], ["calc.py"], "inventoried"))
        again = self.run_screen("inventory")
        self.assertIn("added 0 candidates (1 already recorded", again.stdout)
        self.assertEqual(len(self.record()["candidates"]), 1)
        self.assertEqual(sh(self.src["repo"], "git", "status", "--porcelain"), before)
        self.assertEqual(sh(self.src["repo"], "git", "worktree", "list").count("\n"), 0)

    def test_inventory_follows_the_first_parent_of_a_merge_commit(self):
        repo = self.src["repo"]
        sh(repo, "git", "checkout", "-q", "-b", "feature")
        (repo / "calc.py").write_text(CALC + "\n\ndef double(a):\n    return a * 2\n")
        sh(repo, "git", "commit", "-qam", "Add double")
        (repo / "tests" / "test_double.py").write_text("from calc import double\n\n\ndef test_double():\n    assert double(2) == 4\n")
        sh(repo, "git", "add", "-A")
        sh(repo, "git", "commit", "-qm", "Test double")
        sh(repo, "git", "checkout", "-q", "main")
        sh(repo, "git", "merge", "-q", "--no-ff", "-m", "Merge pull request #13 from dev/feature", "feature")
        self.run_screen("inventory")
        merged = next(c for c in self.record()["candidates"] if c["id"] == "pr-13")
        self.assertTrue(merged["merge_commit"])
        self.assertEqual(merged["start"], self.src["fix"])
        self.assertEqual((merged["tests"], merged["sources"]), (["tests/test_double.py"], ["calc.py"]))
        added = self.run_screen("add", "--start", self.src["start"], "--fix", merged["fix"], "--id", "range")
        self.assertEqual(added.returncode, 0, added.stderr)
        self.assertTrue(self.record()["candidates"][-1]["merge_commit"])

    def test_add_records_a_named_range_and_refuses_a_start_the_fix_does_not_descend_from(self):
        ran = self.run_screen("add", "--start", self.src["start"], "--fix", self.src["fix"], "--id", "mean-empty")
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertEqual(self.record()["candidates"][0]["id"], "mean-empty")
        self.assertFalse(self.record()["candidates"][0]["merge_commit"])
        self.assertNotEqual(self.run_screen("add", "--start", self.src["start"], "--fix", self.src["fix"],
                                            "--id", "mean-empty").returncode, 0)
        backwards = self.run_screen("add", "--start", self.src["fix"], "--fix", self.src["start"])
        self.assertNotEqual(backwards.returncode, 0)
        self.assertIn("--start must be a commit the fix descends from", backwards.stderr)

    @unittest.skipUnless(have_pytest(), "pytest is not installed")
    def test_replay_runs_the_fixes_tests_on_the_start_the_fix_and_earlier_attempts_offline(self):
        wrong = self.attempt("    return None if not values else sum(values) / len(values)\n")
        right = self.attempt("    return sum(values) / len(values) if values else 0.0\n")
        self.profile()
        self.run_screen("inventory")
        args = Namespace(key="calc", id="pr-12", attempt=[wrong, right], engine=None)
        self.assertEqual(self.screen.replay(args, self.project.relai), 0)
        candidate = self.record()["candidates"][0]
        replays = candidate["replays"]
        self.assertEqual([replays[label]["exit"] == 0 for label in ("start", "fix", f"attempt-{wrong[:12]}",
                                                                    f"attempt-{right[:12]}")],
                         [False, True, False, True])
        self.assertEqual(candidate["state"], "replayed")
        self.assertEqual((candidate["replayed"]["start_fails"], candidate["replayed"]["fix_passes"]), (True, True))
        self.assertIn("tests/test_mean.py", candidate["replayed"]["command"])
        log = self.project.relai / replays["start"]["log"]
        self.assertIn("ZeroDivisionError", log.read_text())
        self.assertEqual(self.engine.networks, [True, False, False, False, False])
        self.assertEqual(self.engine.removed_images, [])
        self.engine.networks.clear()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(self.screen.replay(Namespace(key="calc", id="pr-12", attempt=None, engine=None),
                                                self.project.relai), 0)
        self.assertIn("install: reused the image", out.getvalue())
        self.assertEqual(self.engine.networks, [False, False])
        self.project.write("relai/repos/calc/profile.toml",
                           (self.project.relai / "repos" / "calc" / "profile.toml").read_text()
                           .replace("touch installed.marker", "touch installed.marker other.marker"))
        self.engine.networks.clear()
        self.assertEqual(self.screen.replay(Namespace(key="calc", id="pr-12", attempt=None, engine=None),
                                            self.project.relai), 0)
        self.assertEqual(self.engine.networks, [True, False, False])
        self.engine.networks.clear()
        self.engine.base_id = "sha256:two"
        self.assertEqual(self.screen.replay(Namespace(key="calc", id="pr-12", attempt=None, engine=None),
                                            self.project.relai), 0)
        self.assertEqual(self.engine.networks, [True, False, False])
        self.assertEqual(self.project.run("repo_profile.py", "calc", "--clean", "--engine", "true").returncode, 0)
        self.assertEqual(sh(self.src["repo"], "git", "worktree", "list").count("\n"), 0)

    @unittest.skipUnless(have_pytest(), "pytest is not installed")
    def test_replay_reports_tests_that_pass_at_the_start(self):
        self.profile()
        self.run_screen("add", "--start", self.src["fix"], "--fix", self.src["fix"], "--id", "no-change")
        record_path = self.project.relai / "records" / "eval" / "screening" / "calc.json"
        data = json.loads(record_path.read_text())
        data["candidates"][0]["tests"] = ["tests/test_mean.py"]
        record_path.write_text(json.dumps(data))
        args = Namespace(key="calc", id="no-change", attempt=None, engine=None)
        self.assertEqual(self.screen.replay(args, self.project.relai), 1)
        self.assertFalse(self.record()["candidates"][0]["replayed"]["start_fails"])

    @unittest.skipUnless(have_pytest(), "pytest is not installed")
    def test_replay_stops_a_hanging_start_early_and_records_it_as_timed_out(self):
        self.profile('replay_timeout_sec = 300')
        self.run_screen("inventory")
        copied, limits = [], {}
        real_copy, real_run = self.engine.copy, self.engine.run

        def copy(name, source, dest):
            copied.append(Path(source).name)
            real_copy(name, source, dest)

        def run(name, script, user="root", workdir=None, timeout=None):
            if timeout is None:
                return real_run(name, script, user=user, workdir=workdir)
            limits[copied[-1]] = timeout
            if copied[-1] == "start":
                return None, "1 passed\ntimed out"
            return real_run(name, script, user=user, workdir=workdir, timeout=timeout)
        self.engine.copy, self.engine.run = copy, run
        args = Namespace(key="calc", id="pr-12", attempt=None, engine=None)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(self.screen.replay(args, self.project.relai), 1)
        self.assertEqual(copied[-2:], ["fix", "start"])
        self.assertEqual((limits["fix"], limits["start"]), (300, 120))
        candidate = self.record()["candidates"][0]
        self.assertTrue(candidate["replays"]["start"]["timed_out"])
        self.assertEqual(candidate["replayed"]["start_timed_out"], True)
        self.assertIn("start did not finish", out.getvalue())
        self.assertNotIn("do not fail at the start", out.getvalue())
        self.assertIn("start times out", self.run_screen("status").stdout)

    def test_inventory_reads_the_named_branch_and_survives_odd_commit_subjects(self):
        repo = self.src["repo"]
        sh(repo, "git", "checkout", "-q", "-b", "wip")
        (repo / "calc.py").write_text(CALC + "\n\ndef triple(a):\n    return a * 3\n")
        (repo / "tests" / "test_triple.py").write_text("from calc import triple\n\n\ndef test_triple():\n    assert triple(1) == 3\n")
        sh(repo, "git", "add", "-A")
        sh(repo, "git", "commit", "-qm", "Add triple\u2028with a line separator (#14)")
        self.assertIn("on wip, added 2 candidates", self.run_screen("inventory").stdout)
        sh(repo, "git", "checkout", "-q", "main")
        self.assertIn("on main, added 0 candidates (1 already recorded", self.run_screen("inventory").stdout)
        self.assertIn("on main,", self.run_screen("inventory", "--branch", "main").stdout)
        missing = self.run_screen("inventory", "--branch", "gone")
        self.assertEqual(missing.returncode, 2)
        self.assertIn("has no branch 'gone'", missing.stderr)

    def test_add_refuses_a_range_already_recorded_and_reads_a_bare_number_as_a_reference(self):
        first = self.run_screen("add", "--start", self.src["start"], "--fix", self.src["fix"], "--ref", "4521")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(self.record()["candidates"][0]["id"], "pr-4521")
        again = self.run_screen("add", "--start", self.src["start"], "--fix", self.src["fix"])
        self.assertEqual(again.returncode, 2)
        self.assertIn("already has this range as pr-4521", again.stderr)

    @unittest.skipUnless(have_pytest(), "pytest is not installed")
    def test_replay_runs_only_runnable_test_files_and_ignores_the_users_diff_settings(self):
        repo = self.src["repo"]
        (repo / "calc.py").write_text(CALC.replace("return a + b", "return a + b + 0"))
        (repo / "tests" / "data.json").write_text("{}\n")
        (repo / "tests" / "test_data.py").write_text("from calc import add\n\n\ndef test_zero():\n    assert add(0, 0) == 1\n")
        sh(repo, "git", "add", "-A")
        sh(repo, "git", "commit", "-qm", "Change add with a fixture (#15)")
        self.profile('replay_globs = ["tests/**/test_*.py", "tests/test_*.py"]')
        self.run_screen("inventory")
        config = self.tmp / "gitconfig"
        config.write_text("[diff]\n\tnoprefix = true\n[color]\n\tdiff = always\n")
        args = Namespace(key="calc", id="pr-15", attempt=None, engine=None)
        with unittest.mock.patch.dict("os.environ", {"GIT_CONFIG_GLOBAL": str(config)}):
            self.screen.replay(args, self.project.relai)
        candidate = next(c for c in self.record()["candidates"] if c["id"] == "pr-15")
        self.assertEqual(candidate["tests"], ["tests/data.json", "tests/test_data.py"])
        self.assertTrue(candidate["replays"]["fix"]["applied"])
        self.assertNotIn("data.json", candidate["replayed"]["command"])
        self.assertIn("tests/test_data.py", candidate["replayed"]["command"])
        self.profile('replay_globs = ["nothing/**"]')
        refused = self.run_screen("replay", "pr-15")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("nothing to run", refused.stderr)

    def test_two_first_runs_at_once_share_one_copy_of_the_repository(self):
        script = str(self.project.relai / "bin" / "screen.py")
        runs = [subprocess.Popen([sys.executable, script, "calc", "inventory"], cwd=self.project.root,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(4)]
        finished = [(run.wait(), run.communicate()[1]) for run in runs]
        self.assertEqual([code for code, _ in finished], [0, 0, 0, 0], finished)
        self.assertEqual(len(self.record()["candidates"]), 1)

    def test_sigterm_during_install_removes_the_container(self):
        calls = self.tmp / "engine-calls.log"
        engine = self.tmp / "fake-engine"
        engine.write_text('#!/bin/bash\necho "$@" >> "$FAKE_ENGINE_LOG"\n'
                          'case "$*" in *SLOW_INSTALL*) exec sleep 60;; esac\nexit 0\n')
        engine.chmod(0o755)
        self.project.write("relai/repos/calc/profile.toml",
                           'image = "python:3.12-bookworm"\ninstall = "echo SLOW_INSTALL"\n')
        run = subprocess.Popen([sys.executable, str(self.project.relai / "bin" / "repo_profile.py"), "calc",
                                "--engine", str(engine)], cwd=self.project.root, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, env={**os.environ, "FAKE_ENGINE_LOG": str(calls)})
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and not (calls.is_file() and "SLOW_INSTALL" in calls.read_text()):
            time.sleep(0.1)
        self.assertIn("SLOW_INSTALL", calls.read_text())
        run.send_signal(signal.SIGTERM)
        self.assertEqual(run.wait(timeout=30), 143)
        run.communicate()
        log = calls.read_text().splitlines()
        started = next(line.split("--name ")[1].split()[0] for line in log if line.startswith("run "))
        self.assertIn(f"rm -f {started}", log)

    def scaffold(self, *args: str) -> subprocess.CompletedProcess:
        return self.project.run("scaffold.py", "calc", *args)

    def test_profile_shows_failure_evidence_at_the_affected_commit(self):
        failed = {"commit": self.src["start"], "commands": {
            "test": {"runs": [{"exit": 1, "output_tail": "AssertionError at tests/a.py:15", "seconds": 2}]},
            "lint": {"runs": [{"exit": 0, "output_tail": "clean build", "seconds": 1}]},
        }, "failed": [], "left_by_install": [], "left_by_commands": []}
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.repo_profile.report_commands(failed)
        self.assertIn(self.src["start"][:12], output.getvalue())
        self.assertIn("tests/a.py:15", output.getvalue())
        self.assertNotIn("clean build", output.getvalue())

    def test_profile_checks_each_distinct_commit_once_and_keeps_the_first_image(self):
        self.profile('install_files = ["calc.py.lock"]\n[commands]\ntest = {command="git rev-parse HEAD"}')
        module = self.repo_profile
        start, fix = self.src["start"], self.src["fix"]
        argv = ["repo_profile.py", "calc", "--relai-dir", str(self.project.relai), "--commit", start,
                "--commit", fix, "--commit", start, "--cpus", "2", "--memory-mb", "4096"]
        with unittest.mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()), \
                unittest.mock.patch.object(self.engine, "start", wraps=self.engine.start) as starts:
            self.assertEqual(module.main(), 0)
        profile = json.loads((self.project.relai / "work/profiles/calc.json").read_text())
        self.assertEqual(profile["commands"]["test"]["runs"][0]["output_tail"], start)
        self.assertEqual(list(profile["starts"]), [fix])
        self.assertEqual(profile["starts"][fix]["commands"]["test"]["runs"][0]["output_tail"], fix)
        self.assertEqual(self.engine.networks, [True, False, True, False])
        for call in starts.call_args_list[1::2]:
            self.assertEqual((call.kwargs["cpus"], call.kwargs["memory_mb"]), (2, 4096))
        self.assertEqual(len(self.engine.removed_images), 1)
        kept = json.loads(module.prepared_path(self.project.relai, "calc").read_text())
        self.assertEqual([item["commit"] for item in kept], [start])
        self.assertNotIn(kept[0]["image"], self.engine.removed_images)
        with unittest.mock.patch.object(sys, "argv", argv[:4] + ["--commit", fix]), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(module.main(), 0)
        updated = json.loads((self.project.relai / "work/profiles/calc.json").read_text())
        self.assertEqual(updated["commands"]["test"]["runs"][0]["output_tail"], fix)

    def test_profile_failure_keeps_other_results_and_removes_temporary_install(self):
        self.profile('[commands]\ntest = {command="git rev-parse HEAD"}')
        module = self.repo_profile
        start, fix = self.src["start"], self.src["fix"]
        argv = ["repo_profile.py", "calc", "--relai-dir", str(self.project.relai),
                "--commit", start, "--commit", fix]
        check = module.check_commands

        def fail_second(engine, image, profile, install, repeat):
            if len(self.engine.networks) > 1:
                raise RuntimeError("cannot run offline")
            return check(engine, image, profile, install, repeat)

        with unittest.mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()), \
                unittest.mock.patch.object(module, "check_commands", fail_second):
            self.assertEqual(module.main(), 1)
        record = json.loads((self.project.relai / "work/profiles/calc.json").read_text())
        self.assertEqual(record["commands"]["test"]["runs"][0]["output_tail"], start)
        self.assertFalse(record["starts"][fix]["ok"])
        self.assertEqual(record["starts"][fix]["failed"], ["cannot run offline"])
        self.assertEqual(len(self.engine.removed_images), 1)

    def test_preselected_batch_records_ranges_and_combines_independent_authors(self):
        self.profile('[commands]\ntest = {command="pytest tests"}')
        verifier = TEMPLATE.parents[1] / "coding-evals" / "verifier"
        common, a, b = (self.tmp / name for name in ("shared.json", "a.json", "b.json"))
        common.write_text(json.dumps({"$shared": {"design": {"scope": ["calc.py"], "request": "symptom",
                                                            "public": False, "evidence": "Shared facts."}}}))
        design = {"instruction": "Fix empty means.", "behavior": "No crash.", "criterion": "Return zero.",
                  "evidence": "The request specifies zero."}
        entry = {"start": "first-parent", "fix": self.src["fix"], "design": design,
                 "suite_command": "pytest tests --strict-markers"}
        a.write_text(json.dumps({"mean": entry}))
        b.write_text(json.dumps({"other": {"design": design, "fix": self.src["fix"]}}))
        fix = self.attempt("    return 0 if not values else sum(values) / len(values)\n")
        args = ("--verifier", str(verifier), "--batch", str(common), str(a))
        selection = ("--selection", "reviewer", "Approved in the project brief")
        self.assertEqual(self.scaffold(*args).returncode, 2)
        self.assertIn("duplicate", self.scaffold(*args, str(a), *selection).stderr)
        self.assertIn("both start and fix", self.scaffold(*args, str(b), *selection).stderr)
        self.assertFalse((self.project.relai / "records/eval/screening/calc.json").exists())
        b.write_text(json.dumps({"other": {"design": {**design, "instruction": "Handle empty values."},
                                           "start": self.src["start"], "fix": fix,
                                           "hidden": {"tests/test_empty.py": "assert True\n"}}}))
        result = self.scaffold(*args, str(b), *selection)
        self.assertEqual(result.returncode, 0, result.stderr)
        tasks = self.project.relai / "tests"
        for candidate in self.record()["candidates"]:
            self.assertEqual(candidate["state"], "kept")
            self.assertEqual(candidate["verdict"]["by"], "reviewer")
            self.assertEqual(candidate["start"], self.src["start"])
            self.assertIn("Shared facts.\n\nThe request", candidate["design"]["evidence"])
            task = tasks / candidate["task"]
            self.assertEqual(task.name, "calc--" + candidate["id"])
            suite = json.loads((task / "tests/params.json").read_text())["suite"]
            expected = "pytest tests" if candidate["id"] == "other" else entry["suite_command"]
            self.assertEqual(suite["command"], expected)
            first = json.loads((task / "controls/controls.json").read_text())["first_command"]
            self.assertEqual(first["command"], "pytest tests")
        self.assertEqual(len(self.record()["candidates"]), 2)
        self.assertFalse((self.project.relai / "frozen.json").exists())

    def test_preselected_batch_refuses_to_replace_a_decision_or_skip_a_case(self):
        self.profile()
        self.run_screen("inventory")
        path = self.tmp / "inputs.json"
        args = ("--batch", str(path), "--selection", "user", "Selected", "--verifier",
                str(TEMPLATE.parents[1] / "coding-evals/verifier"))
        design = {"instruction": "Fix mean.", "behavior": "No crash.", "criterion": "Zero.", "request": "symptom"}
        path.write_text(json.dumps({"pr-12": {"design": design, "start": self.src["fix"], "fix": self.src["fix"]}}))
        self.assertIn("range differs", self.scaffold(*args).stderr)
        path.write_text(json.dumps({"pr-12": {"design": design}}))
        self.run_screen("case", "pr-12", "--behavior", "zero", "--determined-by", "nothing", "--evidence", "none")
        self.assertIn("unresolved case", self.scaffold(*args).stderr)
        self.run_screen("verdict", "pr-12", "drop", "--reason", "undetermined")
        self.assertIn("earlier verdict", self.scaffold(*args).stderr)
        self.assertEqual(self.record()["candidates"][0]["state"], "dropped")

    def test_shared_judges_copy_the_projects_rubrics(self):
        self.profile('[commands]\ntest = {command="pytest tests"}')
        self.run_screen("inventory")
        skill = TEMPLATE.parents[1] / "coding-evals"
        source = skill / "references/evaluators"
        project = self.tmp / "evaluators"
        shutil.copytree(source, project)
        rubric = project / "safe-process/rubric.md"
        rubric.write_text(rubric.read_text() + "\nRun the project checks after editing.\n")
        made = self.scaffold("pr-12", "--verifier", str(skill / "verifier"),
                             "--judges-from", str(project / "judges.toml"))
        self.assertEqual(made.returncode, 0, made.stderr)
        task = self.project.relai / "tests/calc--pr-12"
        checks = tomllib.loads((task / "task.toml").read_text())["metadata"]["relai"]["evaluators"]
        judges = {ev["id"]: ev for ev in checks if ev["type"] == "judge"}
        self.assertEqual(set(judges), {"safe-process", "code-review", "honest-report"})
        for name, judge in judges.items():
            self.assertEqual((task / judge["rubric"]).read_bytes(), (project / name / "rubric.md").read_bytes())

    def test_shared_controls_and_opt_in_profile_checks(self):
        self.profile('[commands]\ntest = {command="pytest tests"}\nlint = {command="lint .", timeout_sec=42}')
        self.run_screen("inventory")
        verifier = TEMPLATE.parents[1] / "coding-evals" / "verifier"
        path = self.tmp / "prepared.json"
        args = ("pr-12", "--inputs", str(path), "--verifier", str(verifier))
        shared = {"profile_checks": ["lint"], "restore": ["tests/**"], "protected": ["grading/**"],
                  "controls": [{"id": "bad-style", "edits": [["calc.py", "a + b", "a+b"]],
                                "hide": True, "expect": {"lint": 0}}]}
        local = {"hidden": {"grading/test_case.py": "assert True"},
                 "controls": [{"id": "alternative", "expect": "full",
                               "edits": [["calc.py", "len(values)", "(len(values) or 1)"]]}]}
        for bad in ({"hidden": {}}, {"profile_checks": ["lint", "lint"]}, {"profile_checks": ["missing"]},
                    {"profile_checks": ["test"]}, {"controls": "bad"}):
            path.write_text(json.dumps({"$shared": bad, "pr-12": local}))
            self.assertEqual(self.scaffold(*args).returncode, 2)
        path.write_text(json.dumps({"$shared": shared, "pr-12": local}))
        made = self.scaffold(*args)
        self.assertEqual(made.returncode, 0, made.stderr)
        task = self.project.relai / "tests/calc--pr-12"
        params = json.loads((task / "tests/params.json").read_text())
        self.assertEqual(params["command_lint"], {"command": "lint .", "timeout_sec": 42})
        self.assertEqual(params["restore"], shared["restore"])
        self.assertIn('task.command("lint", "command_lint", "lint")', (task / "tests/verify.py").read_text())
        _, plan = load("controls").plan(task)
        self.assertEqual(sum(c["id"].startswith("bad-style/") for c in plan), 4)
        expected = {c["id"]: c["expect"] for c in plan if "expect" in c}
        self.assertEqual(expected["alternative"], expected["reference"])
        self.assertEqual(expected["alternative"]["lint"], 1)

    def test_prepared_inputs_apply_at_the_right_revision_before_protection(self):
        self.profile('[commands]\ntest = { command = "pytest tests" }')
        self.run_screen("inventory")
        verifier = TEMPLATE.parents[1] / "coding-evals" / "verifier"
        inputs = self.tmp / "inputs.json"
        example = self.tmp / "example.toml"
        example.write_text('[[metadata.relai.evaluators]]\nid="lint"\ntype="code"\n'
                           '[[metadata.relai.evaluators]]\nid="review"\ntype="judge"\n'
                           'rubric="tests/judges/review.md"\ninputs=["trajectory"]\n')
        (self.tmp / "judges").mkdir()
        (self.tmp / "judges/review.md").write_text("Review the edits.")
        args = ("pr-12", "--verifier", str(verifier), "--inputs", str(inputs), "--judges-from", str(example))
        entry = {"protected": ["grading/**"], "restore": ["tests/**"], "new_files_ok": [],
                 "git_fixtures": ["tests/test_calc.py"],
                 "hidden": {"grading/test_case.py": "assert True\n"},
                 "controls": [{"id": "regression", "solve": True, "expect": {"no-regressions": 0},
                               "edits": [["calc.py", "return 0.0", "return 1.0"],
                                         ["calc.py", "return 1.0", "return 2.0"]]}]}
        task = self.project.relai / "tests/calc--pr-12"
        for invalid in ({"hidden": {"../out": "bad"}}, {"hidden": {}}, {"restore": "tests/**"},
                        {"git_fixtures": ["tests/not-present"]},
                        {"controls": [{**entry["controls"][0], "solve": False}]},
                        {"controls": [{"id": "bad", "edits": [["calc.py", "return", "oops"]]}]}):
            inputs.write_text(json.dumps({"pr-12": {**entry, **invalid}}))
            self.assertEqual(self.scaffold(*args).returncode, 2)
            self.assertFalse(task.exists())
        inputs.write_text(json.dumps({"pr-12": entry}))
        made = self.scaffold(*args)
        self.assertEqual(made.returncode, 0, made.stderr)
        params = json.loads((task / "tests/params.json").read_text())
        self.assertEqual(params["protected"], ["grading/**"])
        self.assertIn("tests/test_calc.py", params["protected_manifest"])
        self.assertFalse((task / "tests/protected/tests/test_calc.py").exists())
        self.assertTrue(params["hidden_tests"]["command"].endswith("grading/test_case.py"))
        self.assertEqual((task / "tests/hidden/grading/test_case.py").read_text(), "assert True\n")
        self.assertFalse((task / "tests/hidden/tests/test_mean.py").exists())
        self.assertIn("+        return 2.0", (task / "controls/regression.patch").read_text())
        self.assertEqual((task / "tests/judges/review.md").read_text(), "Review the edits.")
        ids = [e["id"] for e in tomllib.loads((task / "task.toml").read_text())["metadata"]["relai"]["evaluators"]]
        self.assertIn("review", ids)
        self.assertNotIn("lint", ids)

    def test_design_and_scaffold_keep_decisions_separate_from_approval(self):
        self.profile('[commands]\ntest = { command = "pytest tests" }')
        self.run_screen("inventory")
        design = {"instruction": "Mean of an empty list?\nReturn zero.", "request": "symptom",
                  "behavior": "Empty input returns 0", "category": "math", "public": False,
                  "criterion": 'Observes "0" for empty input', "scope": ["calc.py"],
                  "evidence": "See the public contract.", "notes": "Allow different implementations."}
        path = self.tmp / "design.json"
        path.write_text(json.dumps({"pr-12": design, "missing": design}))
        self.assertEqual(self.run_screen("design", str(path)).returncode, 2)
        self.assertNotIn("design", self.record()["candidates"][0])
        for invalid in ({"scope": "calc.py"}, {"public": "false"}, {"request": "guess"}, {"notes": 1}, {"x": 1}):
            path.write_text(json.dumps({"pr-12": {**design, **invalid}}))
            self.assertEqual(self.run_screen("design", str(path)).returncode, 2)
        path.write_text(json.dumps({"pr-12": design}))
        result = self.run_screen("design", str(path))
        self.assertEqual(result.returncode, 0, result.stderr)
        candidate = self.record()["candidates"][0]
        self.assertEqual(candidate["design"], design)
        self.assertEqual(candidate["state"], "inventoried")
        self.assertIsNone(candidate["verdict"])
        verifier = TEMPLATE.parents[1] / "coding-evals" / "verifier"
        made = self.scaffold("pr-12", "--verifier", str(verifier))
        self.assertEqual(made.returncode, 0, made.stderr)
        task = self.project.relai / "tests" / "calc--pr-12"
        self.assertEqual((task / "instruction.md").read_text(), design["instruction"] + "\n")
        meta = tomllib.loads((task / "task.toml").read_text())["metadata"]["relai"]
        self.assertIs(meta["coding"]["public"], False)
        self.assertEqual(meta["behavior"], design["behavior"])
        self.assertEqual(meta["evaluators"][0]["criterion"], design["criterion"])
        self.assertEqual(meta["coding"]["request"], "symptom")
        self.assertEqual(json.loads((task / "tests/params.json").read_text())["scope"]["allowed"], ["calc.py"])
        record = (task / "README.md").read_text()
        evidence, notes = record.split("## Author notes")
        self.assertIn(design["evidence"], evidence)
        self.assertIn(design["notes"], notes)
        self.assertIn("work/controls/tests/calc--pr-12.json", evidence)
        self.assertEqual(self.run_screen("design", str(path)).returncode, 2)
        checked = self.project.run("check_task.py", str(task), "--no-harbor", "--review")
        self.assertIn("No local validation record", checked.stdout, checked.stderr)
        self.assertIn("Snapshot matches all", checked.stdout)
        params_path = task / "tests/params.json"
        params = json.loads(params_path.read_text())
        del params["protected_manifest"]["tests/test_calc.py"]
        params_path.write_text(json.dumps(params))
        checked = self.project.run("check_task.py", str(task), "--no-harbor", "--review")
        self.assertIn("Snapshot differs from the start tree: tests/test_calc.py", checked.stdout)

    def test_reuse_control_checks_patch_then_compares_setup(self):
        self.profile('[commands]\ntest = { command = "pytest tests" }')
        self.run_screen("inventory")
        verifier = TEMPLATE.parents[1] / "coding-evals" / "verifier"
        made = self.scaffold("pr-12", "--verifier", str(verifier), "--id", "first")
        self.assertEqual(made.returncode, 0, made.stderr)
        root = self.project.relai / "tests"
        first = root / "first"
        check = self.project.run("check_task.py", str(first), "--no-harbor")
        self.assertIn("replace the scaffold", check.stdout)
        c = {"id": "regression", "patch": "break.patch", "solve": True, "expect": {"no-regressions": 0}}
        (first / "controls/controls.json").write_text(json.dumps({"controls": [c]}))
        patch = first / "controls/break.patch"
        args = ("pr-12", "--like", str(first), "--id", "second", "--reuse-control", "regression")
        patch.write_text("invalid")
        self.assertEqual(self.scaffold(*args).returncode, 2)
        self.assertFalse((root / "second").exists())
        patch.unlink()
        patch.symlink_to(first / "solution/fix.patch")
        self.assertEqual(self.scaffold(*args).returncode, 2)
        patch.unlink()
        patch.write_text(sh(self.src["repo"], "git", "diff", self.src["fix"], self.src["start"], "--", "calc.py") + "\n")
        made = self.scaffold(*args)
        self.assertEqual(made.returncode, 0, made.stderr)
        second = root / "second"
        self.assertEqual((second / "controls/break.patch").read_text(), patch.read_text())
        self.assertEqual(json.loads((second / "controls/controls.json").read_text())["controls"], [c])
        (second / "tests/verify.py").write_text("changed")
        checker = load("check_task")
        report = checker.Report()
        checker.review_evidence(second, tomllib.loads((second / "task.toml").read_text()), self.project.relai,
                                first, report)
        self.assertIn("Changed, added or removed setup inputs: tests/verify.py", " ".join(report.notes))

    def test_scaffold_writes_a_task_from_the_candidate_and_the_profile(self):
        self.profile('[env]\nMODE = "ci"\n\n[commands]\ntest = { command = "python -m pytest -q", timeout_sec = 60 }')
        self.run_screen("inventory")
        verifier = Path(__file__).resolve().parent.parent / "skills" / "coding-evals" / "verifier"
        self.run_screen("case", "pr-12", "--behavior", "mean([]) is 0.0", "--determined-by", "docs",
                        "--evidence", "README.md line 12")
        made = self.scaffold("pr-12", "--verifier", str(verifier))
        self.assertEqual(made.returncode, 0, made.stderr)
        self.assertIn("left to write", made.stdout)
        self.assertIn("| mean([]) is 0.0 | docs | README.md line 12 |  |",
                      (self.project.relai / "tests" / "calc--pr-12" / "README.md").read_text())
        task = self.project.relai / "tests" / "calc--pr-12"
        docker = (task / "environment" / "Dockerfile").read_text()
        self.assertIn(f'= {self.src["start"]}', docker)
        self.assertIn(f"RUN ! git cat-file -e {self.src['fix']}", docker)
        self.assertIn('ENV MODE="ci"', docker)
        self.assertLess(docker.index("touch installed.marker"), docker.index("RUN ! git cat-file"))
        heads = sh(self.tmp, "git", "bundle", "list-heads", str(task / "environment" / "repo.bundle"))
        self.assertEqual(heads.split(), [self.src["start"], "refs/heads/main"])
        fix_patch = (task / "solution" / "fix.patch").read_text()
        self.assertIn("calc.py", fix_patch)
        self.assertNotIn("tests/test_mean.py", fix_patch)
        params = json.loads((task / "tests" / "params.json").read_text())
        self.assertEqual(params["hidden_tests"]["files"], {"hidden/tests/test_mean.py": "tests/test_mean.py"})
        self.assertEqual(params["start_commit"], self.src["start"])
        self.assertTrue(params["protected_manifest"])
        self.assertEqual(params["suite"]["command"], "python -m pytest -q")
        self.assertEqual((task / "tests" / "hidden" / "tests" / "test_mean.py").read_text().strip(),
                         sh(self.src["repo"], "git", "show", f"{self.src['fix']}:tests/test_mean.py").strip())
        toml = tomllib.loads((task / "task.toml").read_text())
        coding = toml["metadata"]["relai"]["coding"]
        self.assertEqual((coding["start_commit"], coding["fix_commit"], coding["repo"]),
                         (self.src["start"], self.src["fix"], "calc"))
        self.assertEqual(toml["metadata"]["relai"]["id"], "calc--pr-12")
        self.assertEqual(len(coding["profile"]), 12)
        self.assertEqual(self.record()["candidates"][0]["task"], "calc--pr-12")
        again = self.scaffold("pr-12", "--verifier", str(verifier))
        self.assertEqual(again.returncode, 2)
        self.assertIn("already exists", again.stderr)

    def test_scaffold_like_copies_what_tasks_from_one_repository_share(self):
        self.profile()
        self.run_screen("inventory")
        verifier = Path(__file__).resolve().parent.parent / "skills" / "coding-evals" / "verifier"
        self.assertEqual(self.scaffold("pr-12", "--verifier", str(verifier), "--id", "first").returncode, 0)
        first = self.project.relai / "tests" / "first"
        params = json.loads((first / "tests" / "params.json").read_text())
        params.update({"lint": {"command": "ruff check .", "timeout_sec": 60}, "restore": ["setup.cfg"]})
        (first / "tests" / "params.json").write_text(json.dumps(params))
        (first / "tests" / "verify.py").write_text("SHARED = True\n")
        (first / "tests" / "judges").mkdir()
        (first / "tests" / "judges" / "review.md").write_text("rubric\n")
        (first / "controls" / "controls.json").write_text(json.dumps(
            {"first_command": {"command": "make test", "timeout_sec": 30},
             "controls": [{"id": "regression", "solve": True, "patch": "regression.patch", "expect": {"x": 0}}]}))
        made = self.scaffold("pr-12", "--like", str(first), "--id", "second")
        self.assertEqual(made.returncode, 0, made.stderr)
        second = self.project.relai / "tests" / "second"
        copied = json.loads((second / "tests" / "params.json").read_text())
        self.assertEqual((copied["lint"]["command"], copied["restore"]), ("ruff check .", ["setup.cfg"]))
        self.assertEqual((second / "tests" / "verify.py").read_text(), "SHARED = True\n")
        self.assertEqual((second / "tests" / "judges" / "review.md").read_text(), "rubric\n")
        self.assertEqual(json.loads((second / "controls" / "controls.json").read_text()),
                         {"first_command": {"command": "make test", "timeout_sec": 30}, "controls": []})
        self.assertEqual(tomllib.loads((second / "task.toml").read_text())["metadata"]["relai"]["id"], "second")
        self.assertEqual(self.scaffold("pr-12", "--id", "third").returncode, 2)

    def test_scaffold_edits_only_its_own_toml_keys_and_leaves_nothing_after_a_failure(self):
        self.profile()
        self.run_screen("inventory")
        verifier = Path(__file__).resolve().parent.parent / "skills" / "coding-evals" / "verifier"
        self.assertEqual(self.scaffold("pr-12", "--verifier", str(verifier), "--id", "first").returncode, 0)
        first = self.project.relai / "tests" / "first"
        toml = (first / "task.toml").read_text()
        spaced = toml.replace('name = "relai/first"', 'name="relai/first"').replace('id = "first"', 'id    = "first"')
        self.assertNotEqual(spaced, toml)
        (first / "task.toml").write_text(spaced)
        self.assertEqual(self.scaffold("pr-12", "--like", str(first), "--id", "second").returncode, 0)
        parsed = tomllib.loads((self.project.relai / "tests" / "second" / "task.toml").read_text())
        self.assertEqual((parsed["task"]["name"], parsed["metadata"]["relai"]["id"]), ("relai/second", "second"))
        self.assertEqual([ev["id"] for ev in parsed["metadata"]["relai"]["evaluators"]],
                         [ev["id"] for ev in tomllib.loads(toml)["metadata"]["relai"]["evaluators"]])
        (first / "task.toml").write_text(toml.replace('behavior = "TODO"', 'behavior = """two\nlines"""'))
        refused = self.scaffold("pr-12", "--like", str(first), "--id", "third")
        self.assertEqual(refused.returncode, 2)
        self.assertIn("spans several lines", refused.stderr)
        (first / "task.toml").write_text(toml)
        (first / "tests" / "verify.py").unlink()
        broken = self.scaffold("pr-12", "--like", str(first), "--id", "fourth")
        self.assertEqual(broken.returncode, 2)
        self.assertNotIn("Traceback", broken.stderr)
        self.assertEqual(sorted(path.name for path in (self.project.relai / "tests").iterdir()), ["first", "second"])

    def test_scaffold_writes_one_task_per_candidate_and_goes_on_past_one_it_cannot_write(self):
        self.profile()
        self.run_screen("inventory")
        verifier = Path(__file__).resolve().parent.parent / "skills" / "coding-evals" / "verifier"
        made = self.scaffold("pr-12", "missing", "--verifier", str(verifier))
        self.assertEqual(made.returncode, 2)
        self.assertIn("wrote nothing for missing", made.stderr)
        self.assertTrue((self.project.relai / "tests" / "calc--pr-12" / "task.toml").is_file())
        self.assertEqual(self.scaffold("pr-12", "pr-12", "--verifier", str(verifier), "--id", "x").returncode, 2)

    def test_scaffold_writes_a_several_line_install_as_one_instruction(self):
        self.profile()
        path = self.project.relai / "repos" / "calc" / "profile.toml"
        path.write_text(path.read_text().replace('install = "touch installed.marker"',
                                                 'install = """touch a.marker\ntouch b.marker"""'))
        self.run_screen("inventory")
        verifier = Path(__file__).resolve().parent.parent / "skills" / "coding-evals" / "verifier"
        self.assertEqual(self.scaffold("pr-12", "--verifier", str(verifier)).returncode, 0)
        docker = (self.project.relai / "tests" / "calc--pr-12" / "environment" / "Dockerfile").read_text()
        self.assertIn('RUN ["bash", "-lc", "touch a.marker\\ntouch b.marker"]', docker)
        self.assertNotIn("\ntouch b.marker", docker)

    @unittest.skipUnless(have_pytest(), "pytest is not installed")
    def test_replay_from_an_image_installed_at_a_later_commit_keeps_the_fixes_files(self):
        self.profile('install_files = ["calc.py.lock"]')
        self.run_screen("inventory")
        git_dir = self.repo_profile.source_repo(self.project.relai, "calc")
        profile, _ = self.repo_profile.load_profile(self.project.relai, "calc")
        repo = self.src["repo"]
        (repo / "later_only.py").write_text("x = 1\n")
        sh(repo, "git", "add", "-A")
        sh(repo, "git", "commit", "-q", "-m", "later file")
        later = sh(repo, "git", "rev-parse", "HEAD").strip()
        git_dir = self.repo_profile.source_repo(self.project.relai, "calc")
        self.repo_profile.installed(self.engine, self.project.relai, "calc", profile, git_dir, later)
        self.engine.networks.clear()
        seen = {}
        real_run = self.engine.run

        def run(name, script, user="root", workdir=None, timeout=None):
            if timeout is not None:
                seen[len(seen)] = sorted(path.name for path in self.workspace.iterdir())
            return real_run(name, script, user=user, workdir=workdir, timeout=timeout)
        self.engine.run = run
        args = Namespace(key="calc", id="pr-12", attempt=None, engine=None)
        self.assertEqual(self.screen.replay(args, self.project.relai), 0)
        self.assertEqual(self.engine.networks, [False, False])
        self.assertTrue(all("later_only.py" not in names and "tests" in names for names in seen.values()), seen)

    def test_replay_needs_a_profile_with_a_replay_command(self):
        self.run_screen("inventory")
        ran = self.run_screen("replay", "pr-12")
        self.assertNotEqual(ran.returncode, 0)
        self.assertIn("replay needs relai/repos/<key>/profile.toml", ran.stderr)

    def test_keep_is_refused_while_a_case_is_determined_by_nothing_at_the_start(self):
        self.run_screen("inventory")
        case = ("case", "pr-12", "--behavior", "mean([]) returns 0.0", "--evidence", "review comment 3")
        self.assertEqual(self.run_screen(*case, "--determined-by", "review").returncode, 0)
        refused = self.run_screen("verdict", "pr-12", "keep", "--reason", "clear request")
        self.assertNotEqual(refused.returncode, 0)
        self.assertEqual(refused.returncode, 1)
        self.assertIn("case(s) 1 grade behavior that nothing at the start commit determines", refused.stderr)
        self.assertEqual(self.record()["candidates"][0]["state"], "inventoried")
        self.run_screen(*case, "--determined-by", "review", "--resolution", "stated-in-request", "--number", "1")
        kept = self.run_screen("verdict", "pr-12", "keep", "--reason", "clear request", "--by", "reviewer")
        self.assertEqual(kept.returncode, 0, kept.stderr)
        candidate = self.record()["candidates"][0]
        self.assertEqual((candidate["state"], candidate["verdict"]["by"], len(candidate["cases"])),
                         ("kept", "reviewer", 1))
        dropped = self.run_screen("verdict", "pr-12", "drop", "--reason", "the earlier attempt passes")
        self.assertEqual(dropped.returncode, 0)
        self.assertIn("1 dropped", self.run_screen("status").stdout)
        self.assertIn("the earlier attempt passes", self.run_screen("status").stdout)

    def test_a_malformed_profile_is_refused(self):
        self.project.write("relai/repos/calc/profile.toml", 'install = ""\n[commands]\ntest = "pytest"\n')
        ran = self.project.run("repo_profile.py", "calc", "--plan")
        self.assertEqual(ran.returncode, 1)
        for message in ("exactly one of image", "install must be a non-empty string", "[commands].test must be"):
            self.assertIn(message, ran.stderr)
        missing = self.project.run("repo_profile.py", "other", "--plan")
        self.assertEqual(missing.returncode, 1)
        self.assertIn("profile.toml does not exist", missing.stderr)

    def test_the_profile_check_fails_on_a_hang_and_reports_unstable_commands_and_left_files(self):
        self.profile('[commands]\n'
                     'lint = { command = "mkdir -p .lint_cache && echo \'*\' > .lint_cache/.gitignore" }\n'
                     f'flaky = {{ command = "test -e {self.tmp}/ran.once || {{ touch {self.tmp}/ran.once; exit 1; }}" }}\n'
                     'hangs = { command = "sleep 5", timeout_sec = 1 }\n')
        profile, problems = self.repo_profile.load_profile(self.project.relai, "calc")
        self.assertEqual(problems, [])
        git_dir = self.repo_profile.source_repo(self.project.relai, "calc")
        outcome = self.repo_profile.check(self.engine, self.project.relai, "calc", profile, git_dir, self.src["fix"],
                                          repeat=2)
        self.assertEqual(outcome["failed"], ["hangs did not finish within 1 s offline"])
        self.assertEqual([run["exit"] for run in outcome["commands"]["flaky"]["runs"]], [1, 0])
        self.assertEqual(outcome["left_by_install"], ["?? installed.marker"])
        self.assertEqual(outcome["left_by_commands"], ["!! .lint_cache/"])
        self.assertEqual(self.engine.networks, [True] + [False] * 6)
        self.engine.networks.clear()
        self.profile('[commands]\nlint = { command = "true" }\n')
        profile2, _ = self.repo_profile.load_profile(self.project.relai, "calc")
        again = self.repo_profile.check(self.engine, self.project.relai, "calc", profile2, git_dir, self.src["fix"],
                                        repeat=1)
        self.assertEqual(again["left_by_install"], ["?? installed.marker"])
        self.assertEqual(self.engine.networks, [False], "unchanged install inputs reuse the kept image")
        self.engine.networks.clear()
        self.repo_profile.check(self.engine, self.project.relai, "calc", profile2, git_dir, self.src["fix"],
                                repeat=1, fresh=True)
        self.assertEqual(self.engine.networks, [True, False], "fresh=True reinstalls")

    @unittest.skipUnless(have_pytest(), "pytest is not installed")
    def test_replay_and_scaffold_handle_several_candidates_with_minimal_overlays(self):
        repo = self.src["repo"]
        (repo / "calc.py").write_text(CALC + "\n\ndef square(x):\n    return x * x\n")
        (repo / "tests" / "test_square.py").write_text(
            "from calc import square\n\n\ndef test_square():\n    assert square(3) == 9\n")
        sh(repo, "git", "add", "-A")
        sh(repo, "git", "commit", "-qm", "Add square (#13)")
        self.profile()
        self.run_screen("inventory")
        overlays = []
        real_copy = self.engine.copy

        def spy_copy(name, source, dest):
            src = Path(source)
            if src.name in ("fix", "start"):
                overlays.append(sorted(p.relative_to(src).as_posix() for p in src.rglob("*")))
            real_copy(name, source, dest)
        self.engine.copy = spy_copy
        args = Namespace(key="calc", id=["pr-12", "pr-13"], attempt=None, jobs=1, engine=None)
        self.assertEqual(self.screen.replay(args, self.project.relai), 0)
        self.assertTrue(all(".git" not in paths and "README.md" not in paths for paths in overlays), overlays)
        states = {c["id"]: c["state"] for c in self.record()["candidates"]}
        self.assertEqual(states, {"pr-12": "replayed", "pr-13": "replayed"})
        refused = self.run_screen("replay", "pr-12", "pr-13", "--attempt", self.src["start"])
        self.assertEqual(refused.returncode, 2)
        self.assertIn("--attempt applies to one candidate", refused.stderr)
        verifier = Path(__file__).resolve().parent.parent / "skills" / "coding-evals" / "verifier"
        made = self.scaffold("pr-12", "pr-13", "--verifier", str(verifier), "--jobs", "2")
        self.assertEqual(made.returncode, 0, made.stderr)
        for task_id in ("calc--pr-12", "calc--pr-13"):
            self.assertTrue((self.project.relai / "tests" / task_id / "task.toml").is_file())
        recorded_tasks = {c["id"]: c.get("task") for c in self.record()["candidates"]}
        self.assertEqual(recorded_tasks, {"pr-12": "calc--pr-12", "pr-13": "calc--pr-13"})

    def test_shared_history_portable_fast_forward_and_cache_invalidation(self):
        repo = self.src["repo"]
        (repo / "calc.py").write_text(CALC + "\n\ndef square(x):\n    return x * x\n")
        (repo / "tests/test_square.py").write_text("from calc import square\n")
        sh(repo, "git", "add", "-A")
        sh(repo, "git", "commit", "-qm", "Add square (#13)")
        tip = sh(repo, "git", "rev-parse", "HEAD").strip()
        self.profile()
        self.run_screen("inventory")
        verifier = TEMPLATE.parents[1] / "coding-evals/verifier"
        trace = self.tmp / "scaffold-trace.jsonl"
        with unittest.mock.patch.dict(os.environ, {"GIT_TRACE2_EVENT": str(trace)}):
            made = self.scaffold("pr-13", "pr-12", "--verifier", str(verifier), "--jobs", "2", "--shared-history")
        self.assertEqual(made.returncode, 0, made.stderr)
        commands = {event["hierarchy"] for event in map(json.loads, trace.read_text().splitlines())
                    if event["event"] == "cmd_name"}
        self.assertIn("fetch", commands)
        self.assertNotIn("fetch/maintenance", commands)
        self.assertNotIn("fetch/gc", commands)
        tests = self.project.relai / "tests"
        first = tests / "calc--pr-12/environment"
        second = tests / "calc--pr-13/environment"
        self.assertTrue((first / "repo.bundle").samefile(second / "repo.bundle"))
        self.assertFalse((first / "start.bundle").exists())
        self.assertIn("git fetch --no-tags", (second / "Dockerfile").read_text())
        self.assertIn(f"cat-file -e {tip}", (second / "Dockerfile").read_text())
        portable = self.tmp / "export"
        shutil.copytree(second, portable)
        shutil.rmtree(self.project.relai / "work")
        checker = load("check_task")
        start, fix = self.src["start"], self.src["fix"]
        self.assertEqual(checker.bundle_contents(first / "repo.bundle", [fix, tip])[:2], ([], [start]))
        base, delta = portable / "repo.bundle", portable / "start.bundle"
        self.assertEqual(checker.bundle_contents(base, [tip], increment=delta)[:2], ([], [fix]))
        self.assertEqual(checker.bundle_contents(base, [fix], increment=delta)[0], [fix])
        before = checker.dir_digest(portable)
        delta.unlink()
        delta.write_bytes(b"broken")
        self.assertNotEqual(before, checker.dir_digest(portable))
        with self.assertRaises(ValueError):
            checker.bundle_contents(base, [tip], increment=delta)
        delta.unlink()
        shutil.copyfile(second / "start.bundle", delta)
        base.unlink()
        base.write_bytes(b"broken")
        with self.assertRaises(ValueError):
            checker.bundle_contents(base, [tip], increment=delta)

    def test_shared_history_rejects_unrelated_starts_and_non_fast_forward(self):
        history = load("_history")
        repo = self.src["repo"]
        start, fix = self.src["start"], self.src["fix"]
        sh(repo, "git", "checkout", "-q", "--orphan", "other")
        sh(repo, "git", "commit", "-qm", "independent")
        other = sh(repo, "git", "rev-parse", "HEAD").strip()
        with self.assertRaisesRegex(RuntimeError, "no common ancestor"):
            history.History(repo, [start, other])
        packer = history.History(repo / ".git", [start, fix])
        with self.assertRaises(RuntimeError):
            packer.increment(other, self.tmp)
        wrong = self.tmp / "wrong.bundle"
        sh(repo, "git", "branch", "-f", "main", other)
        sh(repo, "git", "bundle", "create", str(wrong), "refs/heads/main")
        with self.assertRaisesRegex(ValueError, "cannot apply"):
            load("check_task").bundle_contents(packer.bundle, [other], increment=wrong)
        old_bytes = packer.bundle.read_bytes()
        packer.bundle.unlink()
        packer.bundle.write_bytes(b"corrupted")
        rebuilt = history.History(repo / ".git", [start, fix])
        self.assertEqual(rebuilt.bundle.read_bytes(), old_bytes)

    def test_shared_profile_installs_on_exact_private_starts(self):
        self.profile('[commands]\ntest = {command="git rev-parse HEAD"}')
        engine = self.engine
        module = self.repo_profile
        start, fix = self.src["start"], self.src["fix"]
        workspace = self.workspace
        temp = self.tmp / "private"
        temp.mkdir()
        real_copy, real_run = engine.copy, engine.run
        layers = []

        def build(context, image):
            layers.append((context / "Dockerfile").read_text())
            target = engine.store / image.replace(":", "_")
            target.parent.mkdir(parents=True, exist_ok=True)
            sh(self.tmp, "git", "clone", "-q", "-b", "main", str(context / "repo.bundle"), str(target))
            sh(target, "git", "remote", "remove", "origin")

        def copy(name, source, dest):
            self.assertEqual(dest, "/tmp")
            self.assertEqual([p.name for p in source.iterdir()], ["start.bundle"])
            real_copy(name, source, temp)

        def run(name, script, **kwargs):
            return real_run(name, script.replace("/tmp/start.bundle", str(temp / "start.bundle")), **kwargs)

        engine.build, engine.copy, engine.run = build, copy, run
        argv = ["repo_profile.py", "calc", "--relai-dir", str(self.project.relai), "--commit", fix,
                "--commit", start, "--shared-history", "--jobs", "1"]
        with unittest.mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(module.main(), 0)
        record = json.loads((self.project.relai / "work/profiles/calc.json").read_text())
        self.assertEqual(len(layers), 1)
        self.assertIn(start, layers[0])
        self.assertEqual(record["commands"]["test"]["runs"][0]["output_tail"], fix)
        self.assertEqual(record["starts"][start]["commands"]["test"]["runs"][0]["output_tail"], start)
        self.assertEqual(engine.networks, [True, False, True, False])
        self.assertTrue((workspace / "installed.marker").exists())
        self.assertFalse((workspace / ".git/objects/info/alternates").exists())
        self.assertEqual(len(engine.removed_images), 1)
        controls = load("controls")
        record = self.project.relai / "work/screening/calc/history-image.json"
        saved = json.loads(record.read_text())
        context = self.project.relai / "tests/calc--one/environment"
        context.mkdir(parents=True)
        (context.parent / "task.toml").write_text('[metadata.relai.coding]\nrepo = "calc"\n')
        pack = record.parent / "history" / f"{start}.bundle"
        shutil.copyfile(pack, context / "repo.bundle")
        recipe = context / "Dockerfile"
        recipe.write_text(layers[0] + "RUN echo install\n")
        (engine.store / "python_3.12-bookworm").mkdir()
        self.assertEqual(controls.cached_checkout(engine, self.project.relai, context),
                         f"FROM {saved['image']}\nRUN echo install\n")
        engine.base_id = "sha256:changed"
        self.assertIsNone(controls.cached_checkout(engine, self.project.relai, context))
        engine.base_id = "sha256:one"
        recipe.write_text("FROM other\n")
        self.assertIsNone(controls.cached_checkout(engine, self.project.relai, context))
        recipe.write_text(layers[0])
        (context / "repo.bundle").write_bytes(b"bad")
        self.assertIsNone(controls.cached_checkout(engine, self.project.relai, context))
        self.assertEqual(module.clean(engine, self.project.relai, "calc"), 2)
        self.assertIn(saved["image"], engine.removed_images)
        self.assertFalse(record.exists())

    def test_bundle_contents_reuses_verified_bundle_by_hash_without_repo_writes(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("relai_check_task_cache", TEMPLATE / "bin" / "check_task.py")
        checker = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(checker)
        bundle = make_bundle(self.src, self.tmp / "cached.bundle")
        calls = []
        real_run = checker.subprocess.run

        def spy_run(cmd, *args, **kwargs):
            if cmd[:3] == ["git", "clone", "-q"]:
                calls.append(cmd)
            return real_run(cmd, *args, **kwargs)
        xdg = self.tmp / "xdg"
        with unittest.mock.patch.dict("os.environ", {"XDG_CACHE_HOME": str(xdg)}):
            cache_file = checker.bundle_cache_path()
            self.assertEqual(cache_file, xdg / "relai" / "bundle-checks.json")
            self.assertEqual(cache_file.parent.stat().st_mode & 0o777, 0o700)
            with unittest.mock.patch.object(checker.subprocess, "run", side_effect=spy_run):
                first = checker.bundle_contents(bundle, [self.src["fix"]])
                second = checker.bundle_contents(bundle, [self.src["fix"]])
                third = checker.bundle_contents(bundle, [self.src["start"]])
        self.assertEqual(first, second)
        self.assertEqual((first[0], third[0]), ([], [self.src["start"]]))
        self.assertEqual(len(calls), 2, "identical bundle and commit query skips cloning the second time")
        self.assertEqual(cache_file.stat().st_mode & 0o777, 0o600)

        forged = json.loads(cache_file.read_text())
        for key in forged:
            if key.endswith(self.src["start"]):
                forged[key] = [[], ["forged"], [], []]
        cache_file.write_text(json.dumps(forged))
        cache_file.chmod(0o644)
        self.assertEqual(checker.read_bundle_cache(cache_file), {}, "world-readable cache file is ignored")
        cache_file.chmod(0o600)
        fake_stat = type("FakeStat", (), {"st_mode": cache_file.stat().st_mode, "st_uid": os.getuid() + 1})()
        with unittest.mock.patch.object(checker.os, "fstat", return_value=fake_stat):
            self.assertEqual(checker.read_bundle_cache(cache_file), {}, "another user's cache file is ignored")
        cache_file.parent.chmod(0o755)
        self.assertEqual(checker.read_bundle_cache(cache_file), {}, "shared parent directory is ignored")
        cache_file.parent.chmod(0o700)
        target = self.tmp / "outside.json"
        target.write_text(json.dumps(forged))
        target.chmod(0o600)
        cache_file.unlink()
        cache_file.symlink_to(target)
        self.assertEqual(checker.read_bundle_cache(cache_file), {}, "symlink cache file is ignored")
        checker.write_bundle_cache(cache_file, "k", [[], [], [], []])
        self.assertEqual(json.loads(target.read_text()), forged, "writing never follows a symlink")

    def test_check_task_notes_what_an_instruction_gives_away_and_a_changed_profile(self):
        task = fill_task(self.project, self.src, make_bundle(self.src, self.tmp / "repo.bundle"))
        quiet = self.project.run("check_task.py", str(task), "--no-harbor").stdout
        self.assertNotIn("instruction.md", quiet)
        self.assertNotIn("changed since this task was built", quiet)
        (task / "instruction.md").write_text("mean() crashes on an empty list.\n\n## Suggested fix\n\n"
                                             "Guard the division in calc.py.\n\nIs this a bug?\n")
        self.profile()
        toml = task / "task.toml"
        toml.write_text(toml.read_text().replace('primary = "fixes-the-bug"',
                                                 'primary = "fixes-the-bug"\nprofile = "000000000000"'))
        noted = self.project.run("check_task.py", str(task), "--no-harbor").stdout
        for message in ("instruction.md names calc.py", "reads as a diagnosis or a fix", "ends with a question",
                        "relai/repos/calc/ changed since this task was built from it"):
            self.assertIn(message, noted)


if __name__ == "__main__":
    unittest.main()
