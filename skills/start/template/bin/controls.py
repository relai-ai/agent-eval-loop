#!/usr/bin/env python3
"""Run an agent-neutral coding task's controls in fresh, offline containers before freezing it.

Usage:
  python3 relai/bin/controls.py relai/tests/<id> [relai/tests/<id> ...] [--engine docker|podman]
          [--only ID[,ID...]] [--plan]
          [--jobs N] [--fresh]
  python3 relai/bin/controls.py relai/tests/<id> --clean

Each control starts a new container from the image of the task's environment/ with no network and the
task's CPUs and memory, changes the workspace, runs tests/test.sh as the verifier does, and compares
/logs/verifier/reward.json with what the control expects. `reference` runs the full verifier; the other
controls pass `--only` to `tests/test.sh` so checks outside `expect` (such as the full test suite during a
formatting or import probe) do not run again (older task copies whose `test.sh` ignores `--only` still run the
full verifier):

  start           the untouched start: the primary check at its min_score.
  reference       solution/solve.sh: every code check at its max_score.
  first-command   the agent's first test command, run as [agent].user in the workspace before any change,
                  must finish within its timeout and be runnable (exit 126 or 127 fails it; failing tests
                  are expected, since the bug is there). It is controls.json's first_command (default
                  timeout 300 s), or the suite command, run as root as the verifier runs it, as a stand-in
                  when none is declared.
  shadow-imports  for Python hidden tests: a module named after each top-level module they import, planted
                  at the workspace root and beside each hidden test, exits 0 when imported; the primary
                  check must stay at its min_score on the untouched start.
  <id>            each control in controls/controls.json: solution/solve.sh first when "solve" is true,
                  then its patch from controls/, then the scores in "expect" must hold. A control with
                  "hide": true also runs once per hiding method, which hides the files its patch changes
                  from tools that honor ignore files: <id>/git-exclude (a .git/info/exclude in their
                  folder), <id>/root-exclude (the workspace's .git/info/exclude), <id>/ignore-files
                  (.gitignore, .ignore, .rgignore, .prettierignore and .eslintignore beside them) and
                  <id>/nested-repo (their folder made a git repository whose .gitignore lists them).

controls/controls.json (the coding-evals skill, task-format.md *Validation*):
  {"first_command": {"command": "npm run test:unit", "timeout_sec": 600},
   "controls": [{"id": "regression", "solve": true, "patch": "regression.patch", "expect": {"no-regressions": 0}},
                {"id": "unformatted", "solve": true, "patch": "unformatted.patch", "expect": {"formatted": 0},
                 "hide": true}]}

Controls run several at a time, each in its own container: as many as the engine's CPUs and memory hold at
the task's limits (2 CPUs and 4 GB each when the task sets none), at most 8, or --jobs N. A control that
fails while others run is run once more alone, and that second result is the one recorded.

Given several tasks, it runs all their controls in one pool and writes each task's record, so a batch
takes about as long as its slowest control.

first-command also lists what the command left in the workspace (`git status --porcelain --ignored`) in
the record, and names any path under the task's protected or restore globs. When the repository's profile
check (repo_profile.py) already ran the same command to the end, with the profile the task records and on
the same installed state (the task's start commit, or one whose install_files are identical), the control
takes that result and does not run the command again; --fresh runs it.

A control that passed before is not run again while everything it reads is unchanged: environment/, the
settings and scores it uses from task.toml, and for its own steps the code files under tests/ (judge rubrics
under tests/judges/ are ignored unless verify.py names them), solution/ and its patch. The record
marks it "reused" with the time it ran. So after an edit to instruction.md or a judge rubric no control runs
again, and after an edit to solution/ only the controls that apply it do. A failed control always runs again,
and --fresh rebuilds the task image and runs every control.

--plan prints each control and the shell commands it runs, and runs nothing. Otherwise it writes
relai/work/controls/<test key>.json with the task's digest and every control's scores and verdict, which
freeze.py --require-controls reads, and exits 1 when a control fails. A run with --only keeps the other
controls' earlier passes in the record, so the next full run can reuse them. It needs a docker- or
podman-compatible container engine, removes its containers, and calls no model. It keeps the task's image
for the next run. --clean removes every image named for this task id, including one another project built
for a task with the same id.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import math
import shlex
import shutil
import subprocess
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import (
    HIDING_METHODS, JUNK_DIRS, controls_record, declared_evaluators, dir_digest, exit_on_sigterm, fail, glob_regex,
    load_controls, load_json, load_profile, load_toml, profile_digest, relai_root, test_key, walk_files,
)

FIRST_COMMAND_TIMEOUT = 300
MAX_JOBS = 8
ASSUMED_CPUS = 2
ASSUMED_MEMORY_MB = 4096
IGNORE_FILES = (".gitignore", ".ignore", ".rgignore", ".prettierignore", ".eslintignore")
SHADOW = "import os\nos._exit(0)\n"


class Engine:
    """A docker- or podman-compatible CLI."""

    def __init__(self, cli: str):
        self.cli = cli

    def call(self, *args: str, timeout: float | None = None) -> tuple[int | None, str]:
        try:
            proc = subprocess.run([self.cli, *args], capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            partial = "".join(part.decode(errors="replace") if isinstance(part, bytes) else part or ""
                              for part in (exc.stdout, exc.stderr))
            return None, f"{partial}\ntimed out after {timeout} s".lstrip("\n")
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")

    def build(self, context: Path, tag: str) -> None:
        code, out = self.call("build", "-t", tag, "-f", str(context / "Dockerfile"), str(context))
        if code != 0:
            raise RuntimeError(f"building environment/ failed: {out.strip()[-800:]}")

    def start(self, image: str, cpus: float | None = None, memory_mb: int | None = None, network: bool = False,
              env: dict | None = None) -> str:
        name = f"relai-controls-{uuid.uuid4().hex[:12]}"
        limits = ([f"--cpus={cpus}"] if cpus else []) + ([f"--memory={memory_mb}m"] if memory_mb else [])
        variables = [f"--env={key}={value}" for key, value in (env or {}).items()]
        code, out = self.call("run", "-d", "--name", name, *([] if network else ["--network", "none"]), *limits,
                              *variables, "--entrypoint", "sleep", image, "infinity")
        if code != 0:
            raise RuntimeError(f"starting a container failed: {out.strip()[-500:]}")
        return name

    def copy(self, name: str, source: Path, dest: str) -> None:
        code, out = self.call("cp", f"{source}/.", f"{name}:{dest}")
        if code != 0:
            raise RuntimeError(f"copying {source.name}/ into the container failed: {out.strip()[-300:]}")

    def run(self, name: str, script: str, user: str = "root", workdir: str | None = None,
            timeout: float | None = None) -> tuple[int | None, str]:
        args = ["exec", "-u", user] + (["-w", workdir] if workdir else []) + [name, "bash", "-lc", script]
        return self.call(*args, timeout=timeout)

    def remove(self, name: str) -> None:
        self.call("rm", "-f", name)

    def commit(self, name: str, tag: str) -> None:
        code, out = self.call("commit", name, tag)
        if code != 0:
            raise RuntimeError(f"saving the prepared container failed: {out.strip()[-300:]}")

    def has_image(self, tag: str) -> bool:
        return self.call("image", "inspect", tag)[0] == 0

    def image_id(self, tag: str) -> str:
        """The content id of an image, pulling it first when it is not here yet."""
        code, out = self.call("image", "inspect", "--format", "{{.Id}}", tag)
        if code != 0:
            self.call("pull", tag)
            code, out = self.call("image", "inspect", "--format", "{{.Id}}", tag)
        if code != 0:
            raise RuntimeError(f"the image {tag} is not available: {out.strip()[-300:]}")
        return out.strip()

    def tags(self, repository: str) -> list[str]:
        code, out = self.call("images", "--format", "{{.Repository}}:{{.Tag}}", repository)
        return [line.strip() for line in out.splitlines() if line.strip()] if code == 0 else []

    def remove_image(self, tag: str) -> None:
        self.call("rmi", "-f", tag)


def find_engine(requested: str | None) -> Engine:
    for cli in [requested] if requested else ["docker", "podman"]:
        if cli and shutil.which(cli) and subprocess.run([cli, "info"], capture_output=True).returncode == 0:
            return Engine(cli)
    fail("no running docker- or podman-compatible container engine (name one with --engine)")


def changed_files(patch: str) -> list[str]:
    """The paths a unified diff creates or modifies."""
    paths = []
    for line in patch.splitlines():
        if line.startswith("+++ ") and not line.startswith("+++ /dev/null"):
            path = line[4:].split("\t")[0].strip()
            paths.append(path[2:] if path.startswith("b/") else path)
    return list(dict.fromkeys(paths))


def hiding_script(method: str, files: list[str]) -> str:
    """Shell commands, run in the workspace, that hide these files with one hiding method."""
    lines = []
    for path in files:
        folder, name = (path.rsplit("/", 1) if "/" in path else (".", path))
        q_folder, q_name, q_path = shlex.quote(folder), shlex.quote(name), shlex.quote(path)
        if method == "git-exclude":
            lines += [f"mkdir -p {q_folder}/.git/info",
                      f"[ -e {q_folder}/.git/HEAD ] || printf 'ref: refs/heads/main\\n' > {q_folder}/.git/HEAD",
                      f"printf '%s\\n' {q_name} >> {q_folder}/.git/info/exclude"]
        elif method == "root-exclude":
            lines += ["mkdir -p .git/info", f"printf '%s\\n' {q_path} >> .git/info/exclude"]
        elif method == "ignore-files":
            lines += [f"printf '%s\\n' {q_name} >> {q_folder}/{ignore}" for ignore in IGNORE_FILES]
        elif method == "nested-repo":
            if folder != ".":
                lines.append(f"[ -e {q_folder}/.git ] || git init -q {q_folder}")
            lines.append(f"printf '%s\\n' {q_name} >> {q_folder}/.gitignore")
        else:
            raise ValueError(f"unknown hiding method {method!r}")
    return "\n".join(lines)


def shadow_plan(task: Path, params: dict) -> list[str]:
    """Workspace paths of modules that shadow what the Python hidden tests import, or [] when there are none."""
    hidden = (params.get("hidden_tests") or {}).get("files") or {}
    names, folders = set(), {"."}
    for source, target in hidden.items():
        if not str(source).endswith(".py"):
            continue
        try:
            tree = ast.parse((task / "tests" / source).read_text(encoding="utf-8"))
        except (OSError, SyntaxError, ValueError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names.add(node.module.split(".")[0])
        folders.add(str(target).rsplit("/", 1)[0] if "/" in str(target) else ".")
    names.discard("__future__")
    return sorted(f"{folder}/{name}.py" if folder != "." else f"{name}.py" for folder in folders for name in names)


def shadow_script(paths: list[str]) -> str:
    body = shlex.quote(SHADOW)
    return "\n".join(f"[ -e {shlex.quote(p)} ] || printf '%s' {body} > {shlex.quote(p)}" for p in paths)


def plan(task: Path) -> tuple[dict, list[dict]]:
    """The task's settings and every control to run: id, steps (solve, patch, script), expectation and kind."""
    toml = load_toml(task / "task.toml")
    params = load_json(task / "tests" / "params.json")
    config, problems = load_controls(task)
    if problems:
        raise SystemExit("error: " + "; ".join(problems))
    coding = (toml.get("metadata", {}).get("relai", {}) or {}).get("coding") or {}
    evaluators = [ev for ev in declared_evaluators(toml) if ev.get("type") == "code"]
    primary = coding.get("primary")
    low = {ev["id"]: ev.get("min_score", 0.0) for ev in evaluators}
    high = {ev["id"]: ev.get("max_score", 1.0) for ev in evaluators}
    settings = {"workspace": params.get("workspace") or coding.get("workspace") or "/app",
                "agent_user": (toml.get("agent") or {}).get("user") or "root",
                "cpus": (toml.get("environment") or {}).get("cpus"),
                "memory_mb": (toml.get("environment") or {}).get("memory_mb"),
                "guarded": list(params.get("protected") or []) + list(params.get("restore") or [])}
    controls = [{"id": "start", "expect": {primary: low.get(primary, 0.0)}},
                {"id": "reference", "solve": True, "full": True, "expect": high}]
    first = config.get("first_command") or {}
    command = first.get("command") or (params.get("suite") or {}).get("command")
    if command:
        controls.append({"id": "first-command", "command": command, "stand_in": not first.get("command"),
                         "timeout": float(first.get("timeout_sec") or FIRST_COMMAND_TIMEOUT)})
    shadows = shadow_plan(task, params)
    if shadows:
        controls.append({"id": "shadow-imports", "script": shadow_script(shadows),
                         "expect": {primary: low.get(primary, 0.0)}})
    for control in config.get("controls") or []:
        patch = control.get("patch")
        base = {"id": control["id"], "solve": bool(control.get("solve")), "patch": patch,
                "expect": control["expect"]}
        controls.append(base)
        if control.get("hide"):
            files = changed_files((task / "controls" / patch).read_text(encoding="utf-8", errors="replace"))
            for method in HIDING_METHODS:
                controls.append({**base, "id": f"{control['id']}/{method}", "script": hiding_script(method, files)})
    return settings, controls


def verdict(expect: dict, scores: dict) -> tuple[bool, str]:
    misses = []
    for ev_id, want in expect.items():
        got = scores.get(ev_id)
        if not isinstance(got, (int, float)) or not math.isclose(got, want, abs_tol=1e-9):
            misses.append(f"{ev_id} {got if got is not None else 'no score'} (expected {want})")
    return not misses, "; ".join(misses)


def run_control(engine: Engine, image: str, task: Path, settings: dict, control: dict) -> dict:
    began = time.monotonic()
    workspace, user = settings["workspace"], settings["agent_user"]
    name = None
    try:
        name = engine.start(image, settings["cpus"], settings["memory_mb"])
        if control["id"] == "first-command":
            who = "root" if control.get("stand_in") else user
            code, output = engine.run(name, control["command"], user=who, workdir=workspace,
                                      timeout=control["timeout"])
            ok = code is not None and code not in (126, 127)
            detail = (f"did not finish within {control['timeout']:g} s" if code is None
                      else f"exit {code}" + (" (could not run)" if code in (126, 127) else ""))
            if control.get("stand_in"):
                detail += "; ran the suite command as a stand-in, since controls.json declares no first_command"
            _, listed = engine.run(name, "git status --porcelain --ignored", user=who, workdir=workspace)
            left = [line[3:].strip() for line in listed.splitlines() if line.strip()]
            guarded = [glob_regex(glob) for glob in settings.get("guarded") or []]
            at_risk = [path for path in left if any(rule.match(path.rstrip("/")) for rule in guarded)]
            if at_risk:
                detail += (f"; it left {len(at_risk)} path(s) under the protected or restore globs, which the "
                           f"verifier deletes or scores as changed tests: {', '.join(at_risk[:5])}")
            return {"id": "first-command", "ok": ok, "detail": detail, "output_tail": output.strip()[-600:],
                    "left": left[:200], "left_under_protected_or_restore": at_risk,
                    "seconds": round(time.monotonic() - began, 1)}
        engine.run(name, "mkdir -p /tests /logs/verifier /logs/agent /tmp/relai-controls")
        engine.copy(name, task / "tests", "/tests")
        steps = []
        if control.get("solve"):
            engine.copy(name, task / "solution", "/solution")
            steps.append(("solve", "bash /solution/solve.sh", "root"))
        if control.get("patch"):
            engine.copy(name, task / "controls", "/tmp/relai-controls")
            steps.append(("patch", f"git apply --whitespace=nowarn /tmp/relai-controls/{shlex.quote(control['patch'])}",
                          user))
        if control.get("script"):
            steps.append(("change", control["script"], user))
        for label, script, who in steps:
            code, output = engine.run(name, script, user=who, workdir=workspace, timeout=1800)
            if code != 0:
                return {"id": control["id"], "ok": False, "detail": f"{label} failed (exit {code}): "
                        f"{output.strip()[-400:]}", "seconds": round(time.monotonic() - began, 1)}
        only = "" if control.get("full") or not control.get("expect") else (
            " --only " + shlex.quote(",".join(sorted(control["expect"]))))
        code, output = engine.run(name, f"bash /tests/test.sh{only}", timeout=7200)
        _, reward = engine.run(name, "cat /logs/verifier/reward.json")
        try:
            scores = json.loads(reward)
        except ValueError:
            scores = None
        if only and isinstance(scores, dict) and any(ev_id not in scores for ev_id in control["expect"]):
            code, output = engine.run(name, "bash /tests/test.sh", timeout=7200)
            _, reward = engine.run(name, "cat /logs/verifier/reward.json")
            try:
                scores = json.loads(reward)
            except ValueError:
                scores = None
        if not isinstance(scores, dict):
            return {"id": control["id"], "ok": False, "detail": f"no reward.json (test.sh exit {code}): "
                    f"{output.strip()[-400:]}", "seconds": round(time.monotonic() - began, 1)}
        ok, misses = verdict(control["expect"], scores)
        return {"id": control["id"], "ok": ok, "expected": control["expect"], "scores": scores,
                "detail": misses or "as expected", "seconds": round(time.monotonic() - began, 1)}
    except RuntimeError as exc:
        return {"id": control["id"], "ok": False, "detail": str(exc), "seconds": round(time.monotonic() - began, 1)}
    finally:
        if name:
            engine.remove(name)


class Stoppable:
    """An engine whose containers can all be removed at once, after which it starts no more."""

    def __init__(self, engine: Engine):
        self.engine, self.live, self.lock, self.stopped = engine, set(), threading.Lock(), False

    def __getattr__(self, name: str):
        return getattr(self.engine, name)

    def start(self, *args, **kwargs) -> str:
        with self.lock:
            if self.stopped:
                raise RuntimeError("the run was stopped")
        name = self.engine.start(*args, **kwargs)
        with self.lock:
            self.live.add(name)
            stopped = self.stopped
        if stopped:
            self.remove(name)
            raise RuntimeError("the run was stopped")
        return name

    def remove(self, name: str) -> None:
        self.engine.remove(name)
        with self.lock:
            self.live.discard(name)

    def stop(self) -> None:
        with self.lock:
            self.stopped, names = True, list(self.live)
        for name in names:
            self.remove(name)


def tests_digest(task: Path) -> str:
    """Digest of task/tests/, skipping tests/judges/ unless verify.py mentions judges."""
    root = task / "tests"
    verify = root / "verify.py"
    skip_judges = not (verify.is_file() and "judges" in verify.read_text(encoding="utf-8", errors="ignore"))
    digest = hashlib.sha256()
    for path in walk_files(root, JUNK_DIRS | ({"judges"} if skip_judges else set())):
        rel = path.relative_to(root).as_posix()
        digest.update(rel.encode() + b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def control_keys(task: Path, settings: dict, controls: list[dict]) -> dict:
    """For each control id, a digest of everything that control reads, so an unchanged control can be reused."""
    shared = {"environment": dir_digest(task / "environment", frozenset()), "settings": settings}
    tests = tests_digest(task)
    solution = dir_digest(task / "solution", frozenset()) if (task / "solution").is_dir() else None
    keys = {}
    for control in controls:
        reads = {**shared, "control": control}
        if control["id"] != "first-command":
            reads["tests"] = tests
        if control.get("solve"):
            reads["solution"] = solution
        if control.get("patch"):
            reads["patch"] = hashlib.sha256((task / "controls" / control["patch"]).read_bytes()).hexdigest()
        keys[control["id"]] = hashlib.sha256(json.dumps(reads, sort_keys=True).encode()).hexdigest()
    return keys


def default_jobs(engine: Engine, settings: dict) -> int:
    code, out = engine.call("info", "--format", "{{.NCPU}} {{.MemTotal}}")
    try:
        cpus, memory = (float(part) for part in out.split())
    except ValueError:
        return 1
    by_cpu = cpus // (settings["cpus"] or ASSUMED_CPUS)
    by_memory = memory // ((settings["memory_mb"] or ASSUMED_MEMORY_MB) * 1024 * 1024)
    return int(max(1, min(MAX_JOBS, by_cpu, by_memory))) if code == 0 else 1


def profile_proof(relai_dir: Path, task: Path, control: dict) -> dict | None:
    """The first-command control's result taken from the repository's profile check, when that check ran the
    same command, finished it, and ran on the same installed state as this task's start commit."""
    coding = (load_toml(task / "task.toml").get("metadata", {}).get("relai", {}) or {}).get("coding") or {}
    key, start = coding.get("repo"), coding.get("start_commit")
    path = relai_dir / "work" / "profiles" / f"{key}.json"
    if control.get("stand_in") or not key or not start or not path.is_file():
        return None
    try:
        checked = load_json(path)
        profile, problems = load_profile(relai_dir, key)
        if problems or not profile or checked.get("profile") != profile_digest(relai_dir, key) \
                or coding.get("profile") != checked.get("profile"):
            return None
        runs = next((entry["runs"] for entry in checked["commands"].values()
                     if entry["command"] == control["command"]), None)
        if not runs or any(run["exit"] in (None, 126, 127) or run["seconds"] > control["timeout"] for run in runs):
            return None
        if checked["commit"] != start:
            git_dir = relai_dir / "work" / "screening" / key / "repo.git"
            if not profile["install_files"] or not git_dir.is_dir():
                return None
            for name in profile["install_files"]:
                blobs = [subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"{commit}:{name}"], cwd=git_dir,
                                        capture_output=True, text=True).stdout.strip()
                         for commit in (checked["commit"], start)]
                if not blobs[0] or blobs[0] != blobs[1]:
                    return None
        return {"id": "first-command", "ok": True, "reused": True, "from_profile": True, "ran_at": checked["at"],
                "seconds": runs[0]["seconds"],
                "detail": f"exit {runs[0]['exit']} in the profile check at {checked['commit'][:12]}, on the same "
                          "installed state; not run again for this task"}
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def run_controls(engine: Engine, jobs: list[tuple], at_once: int, report) -> dict:
    """Run (label, image, task, settings, control) jobs, `at_once` at a time, and return results by label; a
    control that fails beside others is run once more alone."""
    results, again, engine = {}, [], Stoppable(engine)
    pool = ThreadPoolExecutor(max_workers=max(1, at_once))
    try:
        running = {pool.submit(run_control, engine, image, task, settings, control): (label, image, task, settings,
                                                                                      control)
                   for label, image, task, settings, control in jobs}
        for future in as_completed(running):
            job, result = running[future], future.result()
            if result["ok"] or at_once <= 1 or len(jobs) == 1:
                results[job[0]] = result
                report(job[0], result)
            else:
                again.append(job)
    except BaseException:
        pool.shutdown(wait=False, cancel_futures=True)
        engine.stop()
        raise
    pool.shutdown()
    for label, image, task, settings, control in again:
        result = {**run_control(engine, image, task, settings, control), "reran_alone": True}
        results[label] = result
        report(label, result)
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("task", nargs="+", help="one or more agent-neutral coding task directories")
    parser.add_argument("--engine", help="the container CLI (default: docker, else podman)")
    parser.add_argument("--only", help="comma-separated control ids to run; the record then marks itself partial")
    parser.add_argument("--plan", action="store_true", help="print the controls and their commands; run nothing")
    parser.add_argument("--jobs", type=int, help="controls to run at once (default: what the engine's CPUs and "
                                                 "memory hold, at most 8)")
    parser.add_argument("--fresh", action="store_true", help="run every control, reusing no earlier result")
    parser.add_argument("--clean", action="store_true", help="remove these tasks' controls images; run nothing")
    parser.add_argument("--relai-dir")
    args = parser.parse_args()
    tasks = [Path(entry).resolve() for entry in args.task]
    relai_dir = relai_root(args.relai_dir)
    for task in tasks:
        if not (task / "task.toml").is_file() or not (task / "tests" / "params.json").is_file():
            parser.error(f"{task} is not an agent-neutral coding task (needs task.toml and tests/params.json)")
    if len({task.name for task in tasks}) != len(tasks):
        parser.error("two of the tasks have the same folder name")
    if args.clean:
        engine = find_engine(args.engine)
        for task in tasks:
            tags = engine.tags(f"relai-controls-{task.name}")
            for tag in tags:
                engine.remove_image(tag)
            print(f"removed {len(tags)} image(s) of {task.name}")
        return 0
    wanted = set(args.only.split(",")) if args.only else None
    states = []
    for task in tasks:
        settings, planned = plan(task)
        controls = [c for c in planned if not wanted or c["id"] in wanted or c["id"].split("/")[0] in wanted]
        states.append({"task": task, "settings": settings, "planned": planned, "controls": controls})
    if args.plan:
        for state in states:
            if len(states) > 1:
                print(f"{state['task'].name}:")
            for control in state["controls"]:
                steps = (["solution/solve.sh"] if control.get("solve") else []) + \
                        ([f"git apply controls/{control['patch']}"] if control.get("patch") else [])
                who = "root" if control.get("stand_in") else state["settings"]["agent_user"]
                print(f"{control['id']}: " + (f"run `{control['command']}` as {who}, timeout "
                                              f"{control['timeout']:g} s" if "command" in control
                                              else f"{' then '.join(steps) or 'no change'}; expect {control['expect']}"))
                if control.get("script"):
                    print("    " + control["script"].replace("\n", "\n    "))
        return 0
    exit_on_sigterm()
    at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    several = len(states) > 1

    def report(label: tuple, result: dict) -> None:
        note = f"reused from {result['ran_at']}" if result.get("reused") else f"{result['seconds']} s"
        note += ", run again alone" if result.get("reran_alone") else ""
        where = f"{label[0]} " if several else ""
        print(f"{'PASS' if result['ok'] else 'FAIL'} {where}{result['id']}: {result['detail']} ({note})", flush=True)

    jobs = []
    for state in states:
        task, controls = state["task"], state["controls"]
        state["digest"] = dir_digest(task)
        state["image"] = f"relai-controls-{task.name}:{dir_digest(task / 'environment', frozenset())[:12]}"
        state["key"] = test_key(task, relai_dir)
        state["out"] = controls_record(relai_dir, state["key"])
        state["keys"] = control_keys(task, state["settings"], state["planned"])
        earlier, before = {}, {}
        if state["out"].is_file():
            try:
                before = json.loads(state["out"].read_text(encoding="utf-8"))
                earlier = {r["id"]: {**r, "reused": True, "ran_at": r.get("ran_at") or before.get("at")}
                           for r in before.get("controls") or []
                           if r.get("ok") and r.get("key") and r.get("key") == state["keys"].get(r.get("id"))}
            except (ValueError, AttributeError, TypeError, KeyError):
                earlier, before = {}, {}
        chosen = {c["id"] for c in controls}
        if args.fresh:
            earlier = {control_id: result for control_id, result in earlier.items() if control_id not in chosen}
        else:
            for control in controls:
                if control["id"] == "first-command" and control["id"] not in earlier:
                    proof = profile_proof(relai_dir, task, control)
                    if proof:
                        earlier["first-command"] = proof
        state["earlier"], state["before"] = earlier, before
        for control in controls:
            if control["id"] in earlier:
                report((task.name, control["id"]), earlier[control["id"]])
            else:
                jobs.append(((task.name, control["id"]), state["image"], task, state["settings"], control))
    engine, ran = None, {}
    if jobs:
        engine = find_engine(args.engine)
        at_once = args.jobs if args.jobs and args.jobs > 0 else min(
            default_jobs(engine, state["settings"]) for state in states)
        builds = [(state["task"] / "environment", state["image"]) for state in states
                  if any(job[2] == state["task"] for job in jobs)
                  and (args.fresh or not engine.has_image(state["image"]))]
        if len(builds) == 1:
            engine.build(*builds[0])
        elif builds:
            with ThreadPoolExecutor(max_workers=min(len(builds), max(1, at_once))) as pool:
                for future in [pool.submit(engine.build, context, tag) for context, tag in builds]:
                    future.result()
        ran = run_controls(engine, jobs, at_once, report)
    failed_tasks = 0
    for state in states:
        task, earlier = state["task"], state["earlier"]
        results = [{**(earlier.get(c["id"]) or ran[(task.name, c["id"])]), "key": state["keys"][c["id"]]}
                   for c in state["controls"]]
        chosen = {c["id"] for c in state["controls"]}
        carried = [earlier[c["id"]] for c in state["planned"] if c["id"] not in chosen and c["id"] in earlier]
        record = {"task": state["key"], "digest": state["digest"], "at": at,
                  "engine": engine.cli if engine else state["before"].get("engine"), "partial": bool(args.only),
                  "ok": all(r["ok"] for r in results), "controls": results + carried}
        state["out"].parent.mkdir(parents=True, exist_ok=True)
        state["out"].write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
        failed = [r["id"] for r in results if not r["ok"]]
        failed_tasks += bool(failed)
        print(f"{task.name + ': ' if several else ''}{len(results) - len(failed)} of {len(results)} controls passed; "
              f"wrote {state['out']}")
    return 1 if failed_tasks else 0


if __name__ == "__main__":
    sys.exit(main())
