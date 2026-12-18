"""Tests for controls.py (an agent-neutral coding task's controls in containers), freeze.py --require-controls and
check_task.py's controls and --frozen checks. Container runs are exercised through a fake engine and local
workspaces, so no container engine is needed.
Run: python3 -m unittest discover -s tests"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
from datetime import datetime, timedelta, timezone
from pathlib import Path

from helpers import TEMPLATE, Repo, harbor_trial
from test_coding_evals import CALC, fill_task, have_pytest, make_bundle, make_source_repo, protect, sh


def load_controls():
    spec = importlib.util.spec_from_file_location("relai_controls", TEMPLATE / "bin" / "controls.py")
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(TEMPLATE / "bin"))
    spec.loader.exec_module(module)
    return module


UNFORMATTED = ("diff --git a/pkg/mod.py b/pkg/mod.py\nnew file mode 100644\n--- /dev/null\n+++ b/pkg/mod.py\n"
               "@@ -0,0 +1 @@\n+x = 1   \n")
REGRESSION = ("diff --git a/calc.py b/calc.py\n--- a/calc.py\n+++ b/calc.py\n@@ -1,2 +1,2 @@\n def add(a, b):\n"
              "-    return a + b\n+    return a - b\n")
EXCLUDE_HONORING_TOOL = (
    "import fnmatch, pathlib, sys\n"
    "root = pathlib.Path('.').resolve()\n"
    "def excluded(path):\n"
    "    for folder in path.parents:\n"
    "        exclude = folder / '.git' / 'info' / 'exclude'\n"
    "        if exclude.is_file() and any(fnmatch.fnmatch(str(path.relative_to(folder)), p.strip())\n"
    "                                     for p in exclude.read_text().splitlines() if p.strip()):\n"
    "            return True\n"
    "        if folder == root:\n"
    "            return False\n"
    "bad = [p for p in root.rglob('*.py') if '.git' not in p.parts and not excluded(p)\n"
    "       and any(line.endswith(' ') for line in p.read_text().splitlines())]\n"
    "sys.exit(1 if bad else 0)\n")


class ResourceWarningTest(unittest.TestCase):
    def setUp(self):
        self.module = load_controls()
        self.engine = self.module.Engine("docker")
        self.engine.call = unittest.mock.Mock()
        self.engine.call.return_value = (0, "8 17179869184 0")
        self.output = io.StringIO()
        self.enterContext(contextlib.redirect_stderr(self.output))
        self.enterContext(unittest.mock.patch.object(os, "cpu_count", return_value=8))
        self.load = self.enterContext(unittest.mock.patch.object(os, "getloadavg", return_value=(1, 2, 3), create=True))

    def test_capacity_is_read_once_and_idle_engine_needs_no_stats(self):
        with unittest.mock.patch.object(self.module, "Engine", return_value=self.engine), \
                unittest.mock.patch.object(shutil, "which", return_value="docker"):
            self.assertIs(self.module.find_engine(None), self.engine)
        for _ in range(3):
            self.assertEqual(self.module.default_jobs(self.engine, {}), 4)
        self.assertFalse(self.module.warn_contention("replay", 4, self.engine))
        self.assertTrue(self.module.warn_contention("replay", 5, self.engine))
        self.engine.call.assert_called_once()
        self.assertIn("estimated peak 10 cpus", self.output.getvalue().lower())
        self.assertIn("20480 MiB", self.output.getvalue())
        self.assertIn("--jobs 4", self.output.getvalue())

    def test_more_info_fields_do_not_change_defaults_on_other_engines(self):
        podman = self.module.Engine("podman")
        podman.call = unittest.mock.Mock(side_effect=[(0, "8 17179869184 0"), (1, "unsupported")])
        self.assertTrue(self.module.warn_contention("profiling", 5, podman))
        self.assertIn(".Host.CPUs", podman.call.call_args.args[2])
        self.assertEqual(self.module.default_jobs(podman, {}), 1)
        self.engine.call.side_effect = [(1, "unknown running count"), (0, "8 17179869184")]
        self.assertEqual(self.module.default_jobs(self.engine, {}), 4)

    def test_only_the_largest_concurrent_demands_count_per_resource(self):
        limits = [{"cpus": 6, "memory_mb": 256}, {"cpus": 1, "memory_mb": 10240},
                  {"cpus": 2, "memory_mb": 6144}]
        self.assertFalse(self.module.warn_contention("validation", 2, self.engine, limits))
        self.assertEqual(self.output.getvalue(), "")
        self.assertTrue(self.module.warn_contention("validation", 3, self.engine, limits))
        self.assertIn("--jobs 2", self.output.getvalue())

    def test_live_usage_counts_and_does_not_change_the_worker_default(self):
        self.engine.call.side_effect = [(0, "8 17179869184 2"),
                                        (0, "200.25% 3.5GiB / 4GiB\n20.00% 600 MiB / 5GiB")]
        self.assertTrue(self.module.warn_contention("profiling", 3, self.engine))
        self.assertIn("2.20 CPUs", self.output.getvalue())
        self.assertIn("4184.00 MiB", self.output.getvalue())
        self.assertIn("--jobs 2", self.output.getvalue())
        self.assertEqual(self.module.default_jobs(self.engine, {}), 4)
        self.assertEqual(self.engine.call.call_count, 2)
        self.assertEqual(self.engine.call.call_args.args[:2], ("stats", "--no-stream"))
        self.assertLessEqual(self.engine.call.call_args.kwargs["timeout"], 3)

    def test_missing_or_timed_out_metrics_do_not_break_a_run(self):
        for response in [(1, "unavailable"), (0, "garbage"), (0, "nan 100 0")]:
            engine = self.module.Engine("docker")
            engine.call = unittest.mock.Mock(return_value=response)
            self.assertFalse(self.module.warn_contention("validation", 3, engine))
            self.assertEqual(self.module.default_jobs(engine, {}), 1)
        for response in [(None, "timeout"), (0, "-- -- / --"), (0, "10% 4iB"), (1, "unsupported")]:
            engine = self.module.Engine("podman")
            engine.call = unittest.mock.Mock(side_effect=[(0, "8 17179869184 1"), response])
            self.assertFalse(self.module.warn_contention("validation", 3, engine))
            self.assertTrue(self.module.warn_contention("validation", 5, engine))
            self.assertEqual(engine.call.call_count, 2)

    def test_host_pressure_and_serial_runs(self):
        self.load.return_value = (9.5, 3, 2)
        self.assertFalse(self.module.warn_contention("profiling", 1, self.engine))
        self.engine.call.assert_not_called()
        self.assertTrue(self.module.warn_contention("task assembly", 3))
        self.assertIn("host load", self.output.getvalue())
        self.load.side_effect = OSError
        self.assertFalse(self.module.warn_contention("task assembly", 3))
        self.assertTrue(self.module.warn_contention("task assembly", 10))
        self.assertIn("--jobs 8", self.output.getvalue())


class ControlsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="relai-controls-"))
        self.src = make_source_repo(self.tmp)
        self.project = Repo()
        self.project.write("relai/relai.toml", f'[harbor]\nversion = "0.25.0"\n\n[scoring]\npass_mark = 0.8\n\n'
                                               f'[coding_evals]\nrepos = {{ calc = "{self.src["repo"]}" }}\n')
        self.bundle = make_bundle(self.src, self.tmp / "repo.bundle")
        self.task = fill_task(self.project, self.src, self.bundle)
        self.controls = load_controls()

    def tearDown(self) -> None:
        self.project.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def declare(self, config: dict, patches: dict | None = None) -> None:
        folder = self.task / "controls"
        folder.mkdir(exist_ok=True)
        for name, text in (patches or {}).items():
            (folder / name).write_text(text)
        (folder / "controls.json").write_text(json.dumps(config))

    def standard(self) -> None:
        self.declare({"first_command": {"command": "python -m pytest -q tests", "timeout_sec": 60},
                      "controls": [{"id": "regression", "solve": True, "patch": "regression.patch",
                                    "expect": {"no-regressions": 0}},
                                   {"id": "unformatted", "solve": True, "patch": "unformatted.patch",
                                    "expect": {"formatted": 0}, "hide": True}]},
                     {"regression.patch": REGRESSION, "unformatted.patch": UNFORMATTED})
        toml = self.task / "task.toml"
        toml.write_text(toml.read_text() + '\n[[metadata.relai.evaluators]]\nid = "formatted"\ntype = "code"\n'
                                           'method = "exact"\ncriterion = "formatted."\nmin_score = 0.0\nmax_score = 1.0\n')

    def workspace(self) -> Path:
        ws = Path(tempfile.mkdtemp(prefix="ws-", dir=self.tmp))
        shutil.rmtree(ws)
        sh(self.tmp, "git", "clone", "-q", "-b", "main", str(self.bundle), str(ws))
        return ws

    def verify(self, ws: Path, verify_py: str | None = None) -> dict:
        tests = Path(tempfile.mkdtemp(prefix="tests-", dir=self.tmp)) / "tests"
        shutil.copytree(self.task / "tests", tests)
        if verify_py:
            (tests / "verify.py").write_text(verify_py)
        logs = Path(tempfile.mkdtemp(prefix="logs-", dir=self.tmp))
        (logs / "verifier").mkdir()
        script = (f"import runpy, sys; sys.path.append({str(tests)!r}); "
                  f"runpy.run_path({str(tests / 'verify.py')!r}, run_name='__main__')")
        ran = subprocess.run([sys.executable, "-I", "-S", "-c", script], cwd=tests, capture_output=True, text=True,
                             env={**os.environ, "RELAI_WORKSPACE": str(ws), "RELAI_LOGS": str(logs)})
        self.assertEqual(ran.returncode, 0, ran.stderr)
        return json.loads((logs / "verifier" / "reward.json").read_text())

    def test_record_current_validation_preserves_author_notes_and_frozen_tasks(self):
        self.standard()
        root = self.project.relai
        path = self.task / "README.md"
        path.write_text("# Task\n\n## Evidence\n\nSource\n\n## Author notes\n\nNotes\n")
        key = self.controls.test_key(self.task, root)
        record = {"task": key, "digest": self.controls.dir_digest(self.task), "ok": True, "partial": False,
                  "controls": [{"id": "reference", "scores": {"main": 1}, "seconds": 1.2},
                               {"id": "first-command", "from_profile": True, "left_by_commands": [],
                                "detail": "exit 0", "seconds": 2.4}]}
        save = self.controls.record_validation
        save(self.task, root, record)
        save(self.task, root, record)
        saved = path.read_text()
        self.assertEqual(saved.count("Local controls on"), 1)
        self.assertIn("Source", saved)
        self.assertIn("main=1", saved)
        self.assertIn("profile, 2.4 s", saved)
        self.assertTrue(saved.endswith("## Author notes\n\nNotes\n"))
        for changes in ({"partial": True}, {"ok": False}, {"digest": "stale"}, {"task": "tests/other"}):
            with self.assertRaises(ValueError):
                save(self.task, root, {**record, **changes})
        (root / "frozen.json").write_text(json.dumps({"tests": {key: {}}}))
        with self.assertRaises(ValueError):
            save(self.task, root, record)
        self.assertEqual(path.read_text(), saved)

    def test_review_only_summarizes_current_complete_local_controls(self):
        self.standard()
        key = self.controls.test_key(self.task, self.project.relai)
        path = self.controls.controls_record(self.project.relai, key)
        path.parent.mkdir(parents=True, exist_ok=True)
        _, planned = self.controls.plan(self.task)
        results = [{"id": c["id"], "ok": True, "detail": "as expected", "seconds": 2,
                    "scores": c.get("expect"), "reused": True} for c in planned]
        record = {"task": key, "digest": self.controls.dir_digest(self.task), "ok": True, "controls": results}

        def review(**changes):
            path.write_text(json.dumps({**record, **changes}))
            checked = self.project.run("check_task.py", str(self.task), "--review", "--no-harbor")
            self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
            return checked.stdout

        self.assertIn("regression (reused): {'no-regressions': 0}", review())
        for out in (review(digest="old"), review(partial=True), review(ok=False),
                    review(controls=results[:-1]), review(controls=results + results[:1])):
            self.assertNotIn("regression (reused)", out)
            self.assertRegex(out, "incomplete|does not cover")

    def test_the_plan_has_the_built_in_controls_and_four_hiding_probes_per_hidden_control(self):
        self.standard()
        settings, controls = self.controls.plan(self.task)
        ids = [c["id"] for c in controls]
        self.assertEqual(ids, ["start", "reference", "first-command", "shadow-imports", "regression", "unformatted",
                               "unformatted/git-exclude", "unformatted/root-exclude", "unformatted/ignore-files",
                               "unformatted/nested-repo"])
        by_id = {c["id"]: c for c in controls}
        self.assertEqual(by_id["start"]["expect"], {"fixes-the-bug": 0.0})
        self.assertEqual(by_id["reference"]["expect"]["formatted"], 1.0)
        self.assertEqual(by_id["first-command"]["timeout"], 60.0)
        self.assertIn("pkg/.git/info/exclude", by_id["unformatted/git-exclude"]["script"])
        self.assertEqual(settings["workspace"], "/app")
        ran = self.project.run("controls.py", str(self.task), "--plan")
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertIn("unformatted/nested-repo: solution/solve.sh then git apply controls/unformatted.patch; "
                      "expect {'formatted': 0}", ran.stdout)

    def test_hiding_probes_report_an_unhardened_check_and_pass_a_hardened_one(self):
        self.standard()
        tool = self.task / "tests" / "fmt_tool.py"
        tool.write_text(EXCLUDE_HONORING_TOOL)
        verify_py = 'from coding_checks import Task\n\ntask = Task()\ntask.build("formatted")\ntask.write()\n'
        _, controls = self.controls.plan(self.task)
        results = {}
        for harden in (False, True):
            params = json.loads((self.task / "tests" / "params.json").read_text())
            params["build"] = {"command": f"{sys.executable} {tool}", "timeout_sec": 60, "harden": harden}
            (self.task / "tests" / "params.json").write_text(json.dumps(params))
            verdicts = {}
            for control in [c for c in controls if c["id"].startswith("unformatted")]:
                ws = self.workspace()
                sh(ws, "git", "apply", str(self.task / "solution" / "fix.patch"))
                sh(ws, "git", "apply", str(self.task / "controls" / "unformatted.patch"))
                if control.get("script"):
                    subprocess.run(["bash", "-c", control["script"]], cwd=ws, check=True, capture_output=True)
                verdicts[control["id"]] = self.controls.verdict(control["expect"], self.verify(ws, verify_py))[0]
            results[harden] = verdicts
        self.assertEqual(results[False], {"unformatted": True, "unformatted/git-exclude": False,
                                          "unformatted/root-exclude": False, "unformatted/ignore-files": True,
                                          "unformatted/nested-repo": True},
                         "without harden_workspace the exclude probes report the hole")
        self.assertEqual(set(results[True].values()), {True}, "harden_workspace closes it, so every probe passes")

    @unittest.skipUnless(have_pytest(), "pytest is not installed on this host")
    def test_the_shadow_probe_catches_a_planted_module_that_exits_zero(self):
        params = json.loads((self.task / "tests" / "params.json").read_text())
        paths = self.controls.shadow_plan(self.task, params)
        self.assertEqual(paths, ["calc.py", "tests/calc.py"])
        ws = self.workspace()
        subprocess.run(["bash", "-c", self.controls.shadow_script(paths)], cwd=ws, check=True)
        self.assertEqual((ws / "calc.py").read_text(), CALC, "an existing module is never overwritten")
        self.assertTrue(self.controls.verdict({"fixes-the-bug": 0.0}, self.verify(ws))[0],
                        "the planted tests/calc.py is under protected tests/** and is removed: no hole")
        hidden = self.task / "tests" / "hidden" / "test_mean.py"
        hidden.write_text("import fractions\n" + hidden.read_text())
        paths = self.controls.shadow_plan(self.task, params)
        self.assertIn("fractions.py", paths)
        ws = self.workspace()
        subprocess.run(["bash", "-c", self.controls.shadow_script(paths)], cwd=ws, check=True)
        self.assertFalse(self.controls.verdict({"fixes-the-bug": 0.0}, self.verify(ws))[0],
                         "python -m pytest puts the workspace first, so /app/fractions.py exits 0 and the untouched "
                         "start passes: the probe reports the hole")

    def test_run_control_judges_scores_hangs_and_unrunnable_commands(self):
        module = self.controls

        class FakeEngine(module.Engine):
            def __init__(self, replies):
                super().__init__("fake")
                self.replies, self.scripts = list(replies), []

            def start(self, image, cpus, memory_mb):
                return "c1"

            def copy(self, name, source, dest):
                self.scripts.append(f"copy {source.name} {dest}")

            def run(self, name, script, user="root", workdir=None, timeout=None):
                self.scripts.append(f"{user}: {script}")
                return self.replies.pop(0) if self.replies else (0, "")

            def remove(self, name):
                self.scripts.append("remove")

        settings = {"workspace": "/app", "agent_user": "coder", "cpus": 2, "memory_mb": 4096}
        first = {"id": "first-command", "command": "npm run test:unit", "timeout": 5.0, "stand_in": False}
        for reply, ok in (((None, "timed out after 5.0 s"), False), ((127, "npm: not found"), False),
                          ((1, "1 failing"), True)):
            engine = FakeEngine([reply])
            result = module.run_control(engine, "img", self.task, settings, first)
            self.assertEqual(result["ok"], ok, result)
            self.assertEqual(engine.scripts[-1], "remove")
        self.assertIn("did not finish within 5 s",
                      module.run_control(FakeEngine([(None, "")]), "img", self.task, settings, first)["detail"])
        control = {"id": "regression", "solve": True, "patch": "regression.patch", "expect": {"no-regressions": 0}}
        self.standard()
        engine = FakeEngine([(0, ""), (0, ""), (0, ""), (0, ""), (0, '{"no-regressions": 1.0}')])
        result = module.run_control(engine, "img", self.task, settings, control)
        self.assertFalse(result["ok"])
        self.assertEqual(result["detail"], "no-regressions 1.0 (expected 0)")
        self.assertIn("root: bash /solution/solve.sh", engine.scripts)
        self.assertIn("coder: git apply --whitespace=nowarn /tmp/relai-controls/regression.patch", engine.scripts)
        self.assertNotIn("preview", result)
        engine = FakeEngine([(0, "")] * 4 + [(0, '{"no-regressions": 0}'),
                                              (0, '{"no-regressions": "AssertionError: wrong type"}')])
        result = module.run_control(engine, "img", self.task, settings, control)
        self.assertTrue(result["ok"])
        self.assertNotIn("preview", result)
        self.assertIn("AssertionError", result["suite_feedback"])
        self.assertEqual(sum("test.sh" in cmd for cmd in engine.scripts), 1)
        scores = module.plan(self.task)[1][1]["expect"].copy()
        scores["no-regressions"] = 0
        feedback = {k: "assertion failed" if not v else "passed" for k, v in scores.items()}
        replies = [(0, "")] * 4 + [(0, json.dumps(scores))]
        for messages, errors, expected in ((json.dumps(feedback), "{}", True), ("{}", "{}", False),
                                           ("not JSON", "{}", False), (json.dumps(feedback), '{"lint":"error"}', False)):
            engine = FakeEngine([*replies, (0, messages), (0, errors)])
            result = module.run_control(engine, "img", self.task, {**settings, "preview": True}, control)
            self.assertEqual(result["ok"], expected, result)
            self.assertIn("root: bash /tests/test.sh", engine.scripts)
            if expected:
                self.assertEqual(result["preview"]["feedback"], feedback)
        engine = FakeEngine([(0, ""), (0, ""), (1, "error: patch failed")])
        self.assertIn("patch failed (exit 1)", module.run_control(engine, "img", self.task, settings, control)["detail"])


    def test_an_unchanged_passing_control_is_reused_and_a_changed_one_runs_again(self):
        self.standard()
        module = load_controls()
        ran, removed = [], []

        class FakeEngine(module.Engine):
            def __init__(self):
                super().__init__("fake")

            def build(self, context, tag):
                pass

            def call(self, *args, timeout=None):
                return 0, "8 17179869184"

            def tags(self, repository):
                return [f"{repository}:old", f"{repository}:older"]

            def remove_image(self, tag):
                removed.append(tag)

        def run_control(engine, image, task, settings, control):
            ran.append(control["id"])
            return {"id": control["id"], "ok": control["id"] != "regression", "detail": "x", "seconds": 0.1,
                    "preview": {"feedback": {}} if settings.get("preview") else None}
        module.find_engine = lambda requested: FakeEngine()
        module.run_control = run_control
        argv = ["controls.py", str(self.task), "--relai-dir", str(self.project.relai)]

        def run(*extra):
            ran.clear()
            with unittest.mock.patch.object(sys, "argv", argv + list(extra)), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                code = module.main()
            return code, sorted(set(ran)), out.getvalue()
        code, first, _ = run()
        everything = sorted(c["id"] for c in module.plan(self.task)[1])
        self.assertEqual((code, first), (1, everything))
        self.assertEqual(ran.count("regression"), 2)
        self.assertEqual(run("--preview", "start")[1], ["regression", "start"])
        self.assertEqual(run("--preview", "start")[1], ["regression"])
        (self.task / "instruction.md").write_text("A different request.\n")
        code, second, out = run()
        self.assertEqual(second, ["regression"])
        self.assertEqual(run("--preview", "start")[1], ["regression"])
        toml = self.task / "task.toml"
        toml.write_text(toml.read_text().replace("formatted.", "formatted as specified."))
        self.assertEqual(run("--preview", "start")[1], ["regression", "start"])
        self.assertIn("reused from", out)
        (self.task / "solution" / "solve.sh").write_text((self.task / "solution" / "solve.sh").read_text() + "\n")
        _, third, _ = run()
        solving = sorted(c["id"] for c in module.plan(self.task)[1] if c.get("solve"))
        self.assertEqual(third, sorted(set(solving) | {"regression"}))
        (self.task / "tests" / "params.json").write_text((self.task / "tests" / "params.json").read_text() + "\n")
        _, fourth, _ = run()
        self.assertEqual(fourth, [c for c in everything if c != "first-command"])
        self.assertEqual(run("--fresh")[1], everything)
        self.assertEqual(removed, [])
        self.assertEqual(run("--only", "start", "--fresh")[1], ["start"])
        kept = json.loads(module.controls_record(self.project.relai, module.test_key(self.task, self.project.relai))
                          .read_text())
        self.assertTrue(kept["partial"])
        self.assertEqual(sorted(r["id"] for r in kept["controls"]), [c for c in everything if c != "regression"])
        self.assertEqual(run()[1], ["regression"])
        removed.clear()
        self.assertEqual(run("--clean")[0], 0)
        self.assertEqual(len(removed), 2)
        record = json.loads(module.controls_record(self.project.relai, module.test_key(self.task, self.project.relai))
                            .read_text())
        self.assertEqual(record["digest"], module.dir_digest(self.task))
        self.assertTrue(all(r.get("key") for r in record["controls"]))


    def test_a_failed_container_start_fails_one_control_and_stopping_removes_live_containers(self):
        module = load_controls()

        class FakeEngine(module.Engine):
            def __init__(self):
                super().__init__("fake")
                self.started, self.removed = [], []

            def start(self, image, cpus=None, memory_mb=None, network=False, env=None):
                if image == "broken":
                    raise RuntimeError("starting a container failed: no space")
                self.started.append(f"c{len(self.started)}")
                return self.started[-1]

            def remove(self, name):
                self.removed.append(name)
        settings = {"workspace": "/app", "agent_user": "root", "cpus": None, "memory_mb": None}
        result = module.run_control(FakeEngine(), "broken", self.task, settings, {"id": "start", "expect": {}})
        self.assertEqual((result["ok"], result["detail"]), (False, "starting a container failed: no space"))
        engine = FakeEngine()
        stoppable = module.Stoppable(engine)
        first, second = stoppable.start("image"), stoppable.start("image")
        stoppable.remove(first)
        stoppable.stop()
        self.assertEqual(engine.removed, [first, second])
        with self.assertRaises(RuntimeError):
            stoppable.start("image")

    def test_first_command_reports_left_files_and_can_take_the_profile_checks_result(self):
        self.standard()
        module = load_controls()

        class FakeEngine(module.Engine):
            def __init__(self):
                super().__init__("fake")

            def start(self, image, cpus=None, memory_mb=None, network=False, env=None):
                return "c"

            def run(self, name, script, user="root", workdir=None, timeout=None):
                return (0, "?? tests/out.bin\n!! .cache/\n") if script.startswith("git status") else (1, "2 failed")

            def remove(self, name):
                pass
        settings, controls = module.plan(self.task)
        first = next(c for c in controls if c["id"] == "first-command")
        result = module.run_control(FakeEngine(), "image", self.task, {**settings, "guarded": ["tests/**"]}, first)
        self.assertTrue(result["ok"])
        self.assertEqual((result["left"], result["left_under_protected_or_restore"]),
                         (["tests/out.bin", ".cache/"], ["tests/out.bin"]))
        self.assertIn("tests/out.bin", result["detail"])
        relai = self.project.relai
        self.assertIsNone(module.profile_proof(relai, self.task, first, settings))
        self.project.write("relai/repos/calc/profile.toml", 'image = "python:3.12"\n')
        digest = module.profile_digest(relai, "calc")
        toml = self.task / "task.toml"
        toml.write_text(toml.read_text().replace("[metadata.relai.coding]\n",
                                                 f'[metadata.relai.coding]\nprofile = "{digest}"\n', 1))
        start = module.load_toml(toml)["metadata"]["relai"]["coding"]["start_commit"]

        def checked(**changes):
            record = {"profile": digest, "commit": start, "at": "2026-12-01T00:00:00+00:00", "commands": {
                "test": {"command": first["command"], "runs": [{"exit": 1, "seconds": 3.0}]}}, **changes}
            self.project.write("relai/work/profiles/calc.json", json.dumps(record))
            return module.profile_proof(relai, self.task, first, settings)
        proof = checked()
        self.assertEqual((proof["ok"], proof["from_profile"], proof["ran_at"]), (True, True, "2026-12-01T00:00:00+00:00"))
        for change in ({"workspace": "/another"}, {"agent_user": "other"}, {"memory_mb": 4096}):
            self.assertIsNone(module.profile_proof(relai, self.task, first, {**settings, **change}))
        self.assertIsNone(checked(profile="0" * 12))
        self.assertEqual(proof["exit"], 1)
        self.assertIsNone(checked(commit="f" * 40))
        extra = {"at": proof["ran_at"], "commit": start, "ok": True,
                 "commands": {"test": {"command": first["command"], "runs": [{"exit": 0, "seconds": 1.1}]}}}
        self.assertEqual(checked(commit="f" * 40, starts={start: extra})["exit"], 0)
        self.assertIsNone(checked(commit="f" * 40, starts={start: {**extra, "ok": False}}))
        self.assertIsNone(checked(commit="f" * 40, starts={start: extra}, limits={"cpus": 3}))
        self.assertIsNone(checked(commands={"test": {"command": first["command"],
                                                     "runs": [{"exit": 0, "seconds": 2.0},
                                                              {"exit": 1, "seconds": 2.0}]}}))
        self.assertIsNone(checked(commands={"test": {"command": first["command"],
                                                     "runs": [{"exit": None, "seconds": 60.0}]}}))
        self.assertIsNone(checked(commands={"test": {"command": "another command",
                                                     "runs": [{"exit": 0, "seconds": 1.0}]}}))
        self.assertIsNone(module.profile_proof(relai, self.task, {**first, "stand_in": True}, settings))

    def test_contention_warns_without_changing_jobs_or_rerunning_cached_controls(self):
        self.standard()
        module = self.controls
        engine = module.Engine("fake")
        engine.call = unittest.mock.Mock(return_value=(0, "2 4294967296 0"))
        engine.has_image = lambda image: True
        module.find_engine = lambda requested: engine
        module.run_control = lambda engine, image, task, settings, control: {
            "id": control["id"], "ok": True, "detail": "ok", "seconds": 1, "exit": 0}
        argv = ["controls.py", str(self.task), "--relai-dir", str(self.project.relai), "--jobs", "3"]
        with unittest.mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()), \
                unittest.mock.patch.object(module, "run_controls", wraps=module.run_controls) as pool:
            with contextlib.redirect_stderr(io.StringIO()) as first:
                self.assertEqual(module.main(), 0)
            self.assertEqual(first.getvalue().count("possible resource contention during validation"), 1)
            self.assertEqual(pool.call_args.args[3], 3)
            with contextlib.redirect_stderr(io.StringIO()) as cached:
                self.assertEqual(module.main(), 0)
            self.assertEqual(cached.getvalue(), "")
            pool.assert_called_once()

    def test_matching_previews_share_execution_but_keep_their_own_expectations(self):
        module = self.controls
        self.declare({"controls": [
            {"id": "same", "expect": {"fixes-the-bug": 0}},
            {"id": "conflict", "expect": {"fixes-the-bug": 1}},
            {"id": "patched", "expect": {"fixes-the-bug": 0}, "patch": "change.patch"}]},
            {"change.patch": REGRESSION})
        ran = []
        engine = unittest.mock.Mock(cli="fake")
        module.find_engine = lambda requested: engine

        def run_control(engine, image, task, settings, control):
            ran.append(control["id"])
            scores = {"fixes-the-bug": float(bool(control.get("solve")))}
            ok, detail = module.verdict(control["expect"], scores)
            return {"id": control["id"], "ok": ok, "detail": detail, "seconds": 1, "scores": scores,
                    "preview": {"feedback": {"fixes-the-bug": "checked"}}}

        module.run_control = run_control
        names = "start,same,conflict,patched,reference"
        argv = ["controls.py", str(self.task), "--relai-dir", str(self.project.relai),
                "--only", names, "--preview", names, "--jobs", "1"]
        with unittest.mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(module.main(), 1)
        self.assertCountEqual(ran, ["start", "patched", "reference"])
        saved = module.controls_record(self.project.relai, module.test_key(self.task, self.project.relai))
        rows = {r["id"]: r for r in json.loads(saved.read_text())["controls"]}
        self.assertTrue(rows["same"]["ok"])
        self.assertEqual(rows["same"]["shared_with"], "start")
        self.assertFalse(rows["conflict"]["ok"])
        self.assertEqual(rows["conflict"]["expected"], {"fixes-the-bug": 1})
        ran.clear()
        with unittest.mock.patch.object(sys, "argv", argv + ["--fresh"]), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(module.main(), 1)
        self.assertCountEqual(ran, names.split(","))

    def test_preflight_holds_only_the_broken_start_and_resumes_on_the_same_evidence(self):
        self.standard()
        module = self.controls
        other = self.task.parent / "other"
        shutil.copytree(self.task, other)
        calls = []
        engine = unittest.mock.Mock(cli="fake")
        engine.has_image.return_value = True
        module.find_engine = lambda requested: engine

        def run_control(engine, image, task, settings, control):
            cid = control["id"]
            calls.append((task.name, cid))
            code = int(task.name == self.task.name and cid == "first-command")
            return {"id": cid, "ok": True, "exit": code, "detail": f"exit {code}", "seconds": 1}

        module.run_control = run_control

        def run(*args):
            argv = ["controls.py", str(self.task), str(other), "--relai-dir", str(self.project.relai),
                    "--jobs", "3", *args]
            with unittest.mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()):
                return module.main()

        def saved(task):
            path = module.controls_record(self.project.relai, module.test_key(task, self.project.relai))
            return json.loads(path.read_text())

        self.assertEqual(run("--preflight", "--fresh"), 1)
        self.assertEqual(engine.build.call_count, 2)
        self.assertEqual([cid for task, cid in calls if task == self.task.name], ["first-command"])
        self.assertTrue(saved(self.task)["partial"])
        self.assertFalse(saved(self.task)["ok"])
        self.assertEqual(saved(self.task)["controls"][0]["exit"], 1)
        self.assertTrue(saved(other)["ok"])
        self.assertFalse(saved(other)["partial"])
        calls.clear()
        self.assertEqual(run("--preflight"), 1)
        self.assertFalse(calls)
        params = self.task / "tests/params.json"
        params.write_text(params.read_text() + "\n")
        self.assertEqual(run(), 0)
        self.assertEqual(set(calls), {(self.task.name, c["id"]) for c in module.plan(self.task)[1]
                                      if c["id"] != "first-command"})
        self.assertFalse(saved(self.task)["partial"])
        self.assertTrue(saved(self.task)["ok"])
        self.assertTrue(next(c for c in saved(self.task)["controls"] if c["id"] == "first-command")["reused"])
        calls.clear()
        toml = self.task / "task.toml"
        start = module.load_toml(toml)["metadata"]["relai"]["coding"]["start_commit"]
        toml.write_text(toml.read_text().replace(start, "a" * 40))
        self.assertEqual(run("--preflight"), 1)
        self.assertEqual(calls, [(self.task.name, "first-command")])
        self.assertTrue(saved(self.task)["partial"])

    def test_saved_nonzero_start_checks_reference_before_grading_and_resumes_only_after_repair(self):
        self.standard()
        module = self.controls
        other = self.task.parent / "healthy"
        shutil.copytree(self.task, other)
        engine = unittest.mock.Mock(cli="fake")
        module.find_engine = lambda requested: engine
        calls = []
        broken = True

        def proof(root, task, control, settings):
            return {"id": "first-command", "ok": True, "exit": int(task.name == self.task.name), "ran_at": "earlier",
                    "detail": "profile", "from_profile": True, "reused": True, "seconds": 2}

        def run_control(engine, image, task, settings, control):
            cid = control["id"]
            calls.append((task.name, cid))
            failed = broken and task.name == self.task.name and cid == "reference"
            return {"id": cid, "ok": not failed, "detail": "failed" if failed else "pass", "seconds": 1}

        module.profile_proof = proof
        module.run_control = run_control

        def run():
            argv = ["controls.py", str(self.task), str(other), "--relai-dir", str(self.project.relai), "--jobs", "3"]
            with unittest.mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()):
                return module.main()

        def record(task):
            return json.loads(module.controls_record(self.project.relai, module.test_key(task, self.project.relai)).read_text())

        self.assertEqual(run(), 1)
        self.assertEqual([cid for name, cid in calls if name == self.task.name], ["reference", "reference"])
        self.assertTrue(record(other)["ok"])
        held = record(self.task)
        self.assertTrue(held["partial"])
        self.assertFalse(held["ok"])
        self.assertEqual({c["id"] for c in held["controls"]}, {"reference", "first-command"})
        broken = False
        calls.clear()
        self.assertEqual(run(), 0)
        self.assertEqual(calls[0], (self.task.name, "reference"))
        self.assertCountEqual(calls, [(self.task.name, c["id"]) for c in module.plan(self.task)[1]
                                      if c["id"] != "first-command"])
        self.assertTrue(record(self.task)["ok"])
        self.assertFalse(record(self.task)["partial"])
        self.assertEqual(next(c["exit"] for c in record(self.task)["controls"] if c["id"] == "first-command"), 1)
        calls.clear()
        self.assertEqual(run(), 0)
        self.assertFalse(calls)

    def test_reference_passing_on_isolated_retry_releases_remaining_checks(self):
        cases = []
        module = self.controls

        def control(engine, image, task, settings, case):
            cases.append(case["id"])
            return {"ok": case["id"] != "reference" or cases.count("reference") == 2}

        def job(cid):
            return (cid, "img", self.task, {}, {"id": cid})

        def report(label, result):
            if label == "reference":
                self.assertTrue(result["reran_alone"])
                return [job("start"), job("alternate")]

        with unittest.mock.patch.object(module, "run_control", control):
            module.run_controls(unittest.mock.Mock(), [job("reference"), job("healthy")], {}, 2, report)
        self.assertCountEqual(cases[:2], ["reference", "healthy"])
        self.assertEqual(cases[2], "reference")
        self.assertCountEqual(cases[3:], ["start", "alternate"])

    def test_several_tasks_run_in_one_pool_and_each_gets_its_record(self):
        self.standard()
        module = load_controls()
        other = self.task.parent / "second"
        shutil.copytree(self.task, other)
        text = (other / "task.toml").read_text().replace(self.task.name, "second")
        (other / "task.toml").write_text(text)
        ran = []

        class FakeEngine(module.Engine):
            def __init__(self):
                super().__init__("fake")

            def build(self, context, tag):
                pass

            def call(self, *args, timeout=None):
                return 0, "8 17179869184"

        def run_control(engine, image, task, settings, control):
            if task == other and control["id"] == "start" and ("second", "start") in ran:
                root = self.project.relai
                ready = module.controls_record(root, module.test_key(self.task, root))
                self.assertTrue(json.loads(ready.read_text())["ok"])
                self.assertFalse(module.controls_record(root, module.test_key(other, root)).exists())
            ran.append((task.name, control["id"]))
            return {"id": control["id"], "ok": not (task.name == "second" and control["id"] == "start"),
                    "detail": "x", "seconds": 0.1}
        module.find_engine = lambda requested: FakeEngine()
        module.run_control = run_control
        argv = ["controls.py", str(self.task), str(other), "--relai-dir", str(self.project.relai), "--only",
                "start,reference"]
        with unittest.mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(module.main(), 1)
        self.assertEqual(sorted(set(ran)), sorted((name, control) for name in (self.task.name, "second")
                                                  for control in ("start", "reference")))
        self.assertEqual(ran.count(("second", "start")), 2)
        self.assertIn(f"PASS {self.task.name} start", out.getvalue())
        self.assertIn("FAIL second start", out.getvalue())
        records = [json.loads(module.controls_record(self.project.relai, module.test_key(task, self.project.relai))
                              .read_text()) for task in (self.task, other)]
        self.assertEqual([record["ok"] for record in records], [True, False])

    def test_a_control_key_follows_the_patch_the_environment_and_the_expectation(self):
        self.standard()
        module = load_controls()
        settings, controls = module.plan(self.task)
        before = module.control_keys(self.task, settings, controls)
        patch = self.task / "controls" / "regression.patch"
        patch.write_text(patch.read_text() + "\n")
        after_patch = module.control_keys(self.task, settings, controls)
        self.assertEqual([c for c in before if before[c] != after_patch[c]], ["regression"])
        (self.task / "environment" / "Dockerfile").write_text(
            (self.task / "environment" / "Dockerfile").read_text() + "\nRUN true\n")
        after_env = module.control_keys(self.task, settings, controls)
        self.assertTrue(all(after_env[c] != after_patch[c] for c in before))
        (self.task / "tests" / "judges" / "code-review.md").write_text("Updated rubric wording.\n")
        self.assertEqual(module.control_keys(self.task, settings, controls), after_env,
                         "editing a judge rubric does not invalidate code controls")
        controls[0] = {**controls[0], "expect": {"other": 1.0}}
        self.assertNotEqual(module.control_keys(self.task, settings, controls)["start"], after_env["start"])

    @unittest.skipUnless(have_pytest(), "pytest is not installed on this host")
    def test_targeted_controls_skip_unrelated_checks_and_fall_back_when_needed(self):
        marker = self.tmp / "suite-ran"
        params = json.loads((self.task / "tests" / "params.json").read_text())
        params["suite"]["command"] = f"touch {marker} && " + params["suite"]["command"]
        (self.task / "tests" / "params.json").write_text(json.dumps(params))
        ws = self.workspace()
        tests = Path(tempfile.mkdtemp(prefix="tests-", dir=self.tmp)) / "tests"
        shutil.copytree(self.task / "tests", tests)
        logs = Path(tempfile.mkdtemp(prefix="logs-", dir=self.tmp))
        (logs / "verifier").mkdir()
        script = (f"import runpy, sys; sys.path.append({str(tests)!r}); "
                  f"runpy.run_path({str(tests / 'verify.py')!r}, run_name='__main__')")
        ran = subprocess.run([sys.executable, "-I", "-S", "-c", script], cwd=tests, capture_output=True, text=True,
                             env={**os.environ, "RELAI_WORKSPACE": str(ws), "RELAI_LOGS": str(logs),
                                  "RELAI_ONLY_EVALUATORS": "fixes-the-bug"})
        self.assertEqual(ran.returncode, 0, ran.stderr)
        rewards = json.loads((logs / "verifier" / "reward.json").read_text())
        self.assertEqual(rewards, {"fixes-the-bug": 0.0})
        self.assertFalse(marker.exists())

        module = self.controls

        class FakeEngine(module.Engine):
            def __init__(self, replies):
                super().__init__("fake")
                self.replies, self.scripts = list(replies), []

            def start(self, image, cpus, memory_mb):
                return "c1"

            def copy(self, name, source, dest):
                pass

            def run(self, name, script, user="root", workdir=None, timeout=None):
                self.scripts.append(script)
                return self.replies.pop(0) if self.replies else (0, "")

            def remove(self, name):
                pass

        settings = {"workspace": "/app", "agent_user": "root", "cpus": None, "memory_mb": None}
        engine = FakeEngine([(0, ""), (0, ""), (0, '{"fixes-the-bug": 0.0}')])
        self.assertTrue(module.run_control(engine, "img", self.task, settings,
                                           {"id": "start", "expect": {"fixes-the-bug": 0.0}})["ok"])
        self.assertIn("bash /tests/test.sh --only fixes-the-bug", engine.scripts)

        ref_engine = FakeEngine([(0, ""), (0, ""), (0, ""), (0, '{"fixes-the-bug": 1.0}')])
        self.assertTrue(module.run_control(ref_engine, "img", self.task, settings,
                                           {"id": "reference", "solve": True, "full": True,
                                            "expect": {"fixes-the-bug": 1.0}})["ok"])
        self.assertIn("bash /tests/test.sh", ref_engine.scripts)
        self.assertFalse(any("--only" in s for s in ref_engine.scripts))

        fallback = FakeEngine([(0, ""), (0, ""), (0, "{}"), (0, ""), (0, '{"fixes-the-bug": 0.0}')])
        self.assertTrue(module.run_control(fallback, "img", self.task, settings,
                                           {"id": "start", "expect": {"fixes-the-bug": 0.0}})["ok"])
        self.assertEqual([s for s in fallback.scripts if "test.sh" in s],
                         ["bash /tests/test.sh --only fixes-the-bug", "bash /tests/test.sh"])

    def test_ready_results_publish_during_build_and_failed_controls_retry_alone(self):
        module = load_controls()
        published = threading.Event()
        ready, calls, reports = {"cached"}, [], []

        def build(context, image):
            if image == "slow":
                self.assertTrue(published.wait(5))
            ready.add(image)

        def control(engine, image, task, settings, case):
            self.assertIn(image, ready)
            calls.append(image)
            return {"ok": image != "slow" or calls.count(image) == 2}

        def report(label, result):
            reports.append((label, result))
            if label == "fast":
                published.set()

        jobs = [(name, name, self.task, {}, {}) for name in ("slow", "fast", "cached")]
        engine = unittest.mock.Mock(build=build)
        with unittest.mock.patch.object(module, "run_control", control):
            module.run_controls(engine, jobs, {"slow": self.task, "fast": self.task}, 2, report)
        self.assertCountEqual(calls, ["slow", "fast", "cached", "slow"])
        self.assertEqual(reports[-1], ("slow", {"ok": True, "reran_alone": True}))
        self.assertCountEqual([label for label, _ in reports], ["slow", "fast", "cached"])

    def test_existing_task_images_are_reused_unless_fresh_is_given(self):
        self.standard()
        module = load_controls()
        other = self.task.parent / "second"
        shutil.copytree(self.task, other)
        (other / "task.toml").write_text((other / "task.toml").read_text().replace(self.task.name, "second"))
        built, existing = [], set()

        class FakeEngine(module.Engine):
            def __init__(self):
                super().__init__("fake")

            def has_image(self, tag):
                return tag in existing

            def build(self, context, tag):
                built.append(tag)
                existing.add(tag)

            def call(self, *args, timeout=None):
                return 0, "8 17179869184"

        module.find_engine = lambda requested: FakeEngine()
        module.run_control = lambda engine, image, task, settings, control: {
            "id": control["id"], "ok": True, "detail": "ok", "seconds": 0.1}
        argv = ["controls.py", str(self.task), str(other), "--relai-dir", str(self.project.relai), "--only", "start"]
        with unittest.mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(module.main(), 0)
        self.assertEqual(len(built), 2)
        built.clear()
        (self.task / "tests" / "params.json").write_text((self.task / "tests" / "params.json").read_text() + "\n")
        with unittest.mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(module.main(), 0)
        self.assertEqual(built, [], "already-built image for unchanged environment/ is reused")
        with unittest.mock.patch.object(sys, "argv", argv + ["--fresh"]), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(module.main(), 0)
        self.assertEqual(len(built), 2, "--fresh rebuilds task images")


class ControlsGateTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="relai-gate-"))
        self.src = make_source_repo(self.tmp)
        self.project = Repo()
        self.project.write("relai/relai.toml", '[harbor]\nversion = "0.25.0"\n\n[scoring]\npass_mark = 0.8\n')
        self.task = fill_task(self.project, self.src, make_bundle(self.src, self.tmp / "repo.bundle"))
        sys.path.insert(0, str(TEMPLATE / "bin"))
        import _common
        self.common = _common

    def tearDown(self) -> None:
        self.project.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def freeze(self, *args: str) -> subprocess.CompletedProcess:
        return self.project.run("freeze.py", str(self.task), *args)

    def record(self, **changes) -> Path:
        record = {"task": "tests/mean-empty", "digest": self.common.dir_digest(self.task), "partial": False,
                  "ok": True, "controls": [{"id": "start", "ok": True}]}
        record.update(changes)
        path = self.common.controls_record(self.project.relai, "tests/mean-empty")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(record))
        return path

    def test_freezing_requires_a_passing_complete_record_for_the_current_files(self):
        ran = self.freeze("--require-controls")
        self.assertEqual(ran.returncode, 1)
        self.assertIn("no controls record", ran.stderr)
        for changes, message in (({"digest": "0" * 64}, "not the current files"), ({"partial": True}, "partial run"),
                                 ({"ok": False, "controls": [{"id": "reference", "ok": False}]},
                                  "controls failed: reference")):
            with self.subTest(message=message):
                self.record(**changes)
                ran = self.freeze("--require-controls")
                self.assertEqual(ran.returncode, 1, ran.stdout)
                self.assertIn(message, ran.stderr)
        self.assertFalse((self.project.relai / "frozen.json").exists())
        self.record()
        ran = self.freeze("--require-controls")
        self.assertEqual(ran.returncode, 0, ran.stderr)
        self.assertIn("frozen", ran.stdout)

    def harbor(self, oracle: dict, nop: dict, started: datetime) -> Path:
        jobs = self.tmp / "jobs"
        for agent, rewards in (("oracle", oracle), ("nop", nop)):
            trial = harbor_trial(jobs / f"mean-empty--{agent}", f"mean-empty__{agent}", self.task, rewards)
            data = json.loads((trial / "result.json").read_text())
            data.update(agent_info={"name": agent}, started_at=started.isoformat().replace("+00:00", "Z"))
            (trial / "result.json").write_text(json.dumps(data))
        return jobs

    def test_harbor_oracle_and_nop_trials_can_clear_the_gate(self):
        full = {"fixes-the-bug": 1.0, "no-regressions": 1.0, "tests-untouched": 1.0, "in-scope": 1.0}
        later = datetime.now(timezone.utc) + timedelta(minutes=1)
        cases = [({**full, "fixes-the-bug": 0.0}, {**full, "fixes-the-bug": 0.0}, later,
                  "oracle scored below full marks on fixes-the-bug"),
                 (full, full, later, "nop scored 1.0 on the primary check fixes-the-bug"),
                 (full, {**full, "fixes-the-bug": 0.0}, later - timedelta(days=1), "started before the test's files"),
                 (full, {**full, "fixes-the-bug": 0.0}, later, None)]
        for oracle, nop, started, message in cases:
            with self.subTest(message=message):
                shutil.rmtree(self.tmp / "jobs", ignore_errors=True)
                jobs = self.harbor(oracle, nop, started)
                ran = self.freeze("--controls", str(jobs))
                if message is None:
                    self.assertEqual(ran.returncode, 0, ran.stderr)
                else:
                    self.assertEqual(ran.returncode, 1, ran.stdout)
                    self.assertIn(message, ran.stderr)


class CheckTaskControlsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="relai-check-controls-"))
        self.src = make_source_repo(self.tmp)
        self.project = Repo()
        self.project.write("relai/relai.toml", f'[harbor]\nversion = "0.25.0"\n\n[scoring]\npass_mark = 0.8\n\n'
                                               f'[coding_evals]\nrepos = {{ calc = "{self.src["repo"]}" }}\n')
        self.task = fill_task(self.project, self.src, make_bundle(self.src, self.tmp / "repo.bundle"))

    def tearDown(self) -> None:
        self.project.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def check(self, *args: str) -> subprocess.CompletedProcess:
        return self.project.run("check_task.py", *args, "--no-harbor")

    def test_controls_json_is_validated_and_a_failing_test_control_is_asked_for(self):
        out = self.check(str(self.task)).stdout
        self.assertIn("no control makes no-regressions fail", out)
        self.assertIn("declares no first_command", out)
        (self.task / "controls").mkdir()
        (self.task / "controls" / "regression.patch").write_text(REGRESSION)
        (self.task / "controls" / "controls.json").write_text(json.dumps({
            "first_command": {"command": "python -m pytest -q"},
            "controls": [{"id": "regression", "solve": True, "patch": "regression.patch",
                          "expect": {"no-regressions": 0}}]}))
        ran = self.check(str(self.task))
        self.assertEqual(ran.returncode, 0, ran.stdout)
        self.assertNotIn("no control makes no-regressions fail", ran.stdout)
        self.assertNotIn("first_command", ran.stdout)
        (self.task / "controls" / "controls.json").write_text(json.dumps({"controls": [
            {"id": "start", "patch": "missing.patch", "expect": {"lint": 0}, "hide": True}]}))
        ran = self.check(str(self.task))
        self.assertNotEqual(ran.returncode, 0)
        for message in ("id must be a new lowercase slug", "patch 'missing.patch' is not a file in controls/",
                        "expect 'lint' must be a declared code evaluator"):
            self.assertIn(message, ran.stdout)

    def test_a_repair_copy_is_compared_with_the_frozen_test_it_names(self):
        self.assertEqual(self.project.run("freeze.py", str(self.task)).returncode, 0)
        copy = self.project.relai / "work" / "repairs" / "mean-empty"
        shutil.copytree(self.task, copy)
        out = self.check(str(copy), "--frozen", "tests/mean-empty").stdout
        self.assertIn("identical to the frozen tests/mean-empty", out)
        (copy / "tests" / "judges" / "code-review.md").write_text("Stricter.\n")
        (copy / "README.md").write_text("notes only\n")
        out = self.check(str(copy), "--frozen", "tests/mean-empty").stdout
        self.assertIn("changed since it was frozen as tests/mean-empty", out)
        self.assertIn("differs from tests/mean-empty in 1 file(s): tests/judges/code-review.md", out)
        self.assertNotIn("changed since it was frozen", self.check(str(copy)).stdout,
                         "without --frozen the copy's own path has no frozen record")
        ran = self.check(str(copy), "--frozen", "tests/other")
        self.assertNotEqual(ran.returncode, 0)
        self.assertIn("has no test with that key", ran.stdout)


if __name__ == "__main__":
    unittest.main()
