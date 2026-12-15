#!/usr/bin/env python3
"""Write the files of a coding task that follow from a screened candidate and its repository profile.

Usage:
  python3 relai/bin/scaffold.py <repo key> <candidate id> [<candidate id> ...]
          (--like relai/tests/<task> | --verifier DIR)
          [--id TASK_ID] [--jobs N]

It reads the candidate from relai/records/eval/screening/<key>.json (screen.py) and the profile from
relai/repos/<key>/profile.toml, and writes relai/tests/<task id>/ (default id: <key>--<candidate id>), which
must not exist yet. Given several candidates, it writes one task for each and goes on past one it cannot write:

  environment/repo.bundle   the start commit and its ancestors, as refs/heads/main.
  environment/Dockerfile    the profile's image (or its Dockerfile), [env], the clone, the HEAD check, the
                            install as the profile's user, then the leak guards: the start commit is present,
                            and the fix commit and each blob the fix adds or changes are absent.
  solution/                 fix.patch (the fix's changes outside its test files) and solve.sh.
  tests/hidden/             the fix's test files that the profile's replay_globs match, mapped to their own
                            paths, with the profile's replay command as hidden_tests.command.
  tests/                    coding_checks.py and test.sh, params.json, verify.py, protected/ and its manifest.
  task.toml                 the commits, fix date, origin and the profile's digest.
  controls/controls.json    first_command and no other control.
  instruction.md, README.md placeholders that list what is left to write; the README also gets a table of
                            the candidate's recorded fairness cases (screen.py case).

--like copies what tasks from one repository share from a task you have already validated: params.json's
commands and globs, verify.py, the judges' rubrics, the verifier files, task.toml's limits and evaluators, and
controls.json's first_command. So a repair made to that task's shared setup reaches the next task. Without
--like, give --verifier (the coding-evals skill's verifier/ folder); the task then gets the hidden tests,
the profile's `test` command as the suite when it has one, and the profile's test_globs as protected files,
and you add the other checks.

It never writes the request, the behavior, the evaluators' criteria for this task, or controls that need a
patch: it prints those as what is left. The hidden tests are the fix's tests unchanged; read them as the
coding-evals skill says (sources.md, *Read the fix's tests*) before relying on them. It reads the source
repository through relai/work/screening/<key>/repo.git and never changes it, and calls no model.
"""

from __future__ import annotations

import argparse
import json
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import REPO_KEY_RE, fail, is_test_path, load_json, load_profile, profile_digest, relai_root
from repo_profile import git, source_repo
from screen import PATCH_OPTIONS, find, record

TASK_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
DEFAULT_JOBS = 4
_RENAME_LOCK = threading.Lock()
PER_TASK_PARAMS = ("hidden_tests", "start_commit", "protected_manifest")
LEFT = [
    "instruction.md: the developer's request (task-format.md, step 4)",
    "task.toml: [metadata.relai].behavior, and each evaluator's criterion for this task",
    "tests/hidden/: read the fix's tests and rewrite what pins the fix's implementation (sources.md)",
    "tests/params.json: scope.allowed and any glob this change needs beyond the shared ones",
    "controls/: a regression control and the lesson's controls, each with its patch",
    "README.md: Evidence and Author notes",
]


def write(path: Path, text: str, mode: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    if mode:
        path.chmod(mode)


def bundle(git_dir: Path, start: str, dest: Path) -> Path:
    """A bundle of the start commit's history as refs/heads/main, and the bare repository it was made from."""
    bare = Path(tempfile.mkdtemp(prefix="relai-scaffold-")) / "start.git"
    git("init", "--quiet", "--bare", str(bare), cwd=git_dir)
    git("fetch", "--quiet", "--no-tags", "--", str(git_dir), f"{start}:refs/heads/main", cwd=bare)
    dest.parent.mkdir(parents=True, exist_ok=True)
    git("bundle", "create", str(dest), "refs/heads/main", cwd=bare)
    return bare


def new_blobs(git_dir: Path, start_only: Path, candidate: dict) -> list[str]:
    """Blob ids of the files the fix adds or changes that the start commit's history does not hold."""
    blobs = []
    for path in candidate["tests"] + candidate["sources"]:
        found = subprocess.run(["git", "rev-parse", "--verify", "--quiet", f"{candidate['fix']}:{path}"],
                               cwd=git_dir, capture_output=True, text=True)
        blob = found.stdout.strip()
        if found.returncode == 0 and blob and subprocess.run(["git", "cat-file", "-e", blob], cwd=start_only,
                                                             capture_output=True).returncode != 0:
            blobs.append(blob)
    return list(dict.fromkeys(blobs))


def dockerfile(relai_dir: Path, key: str, profile: dict, candidate: dict, blobs: list[str]) -> str:
    workspace, user = profile["workspace"], profile["user"]
    quoted = shlex.quote(workspace)
    base = (f"FROM {profile['image']}" if profile.get("image")
            else (relai_dir / "repos" / key / profile["dockerfile"]).read_text(encoding="utf-8").rstrip("\n"))
    lines = [base]
    lines += [f"ENV {name}={json.dumps(str(value))}" for name, value in profile["env"].items()]
    lines += ["COPY repo.bundle /tmp/repo.bundle",
              f"RUN git clone -b main /tmp/repo.bundle {quoted} && rm /tmp/repo.bundle "
              f"&& git -C {quoted} remote remove origin && chown -R {shlex.quote(user)} {quoted}",
              f"WORKDIR {workspace}", *([f"USER {user}"] if user != "root" else []),
              f'RUN test "$(git rev-parse HEAD)" = {candidate["start"]}']
    if profile.get("install"):
        lines.append("RUN " + json.dumps(["bash", "-lc", profile["install"]]))
    lines.append(f"RUN git cat-file -e {candidate['start']}")
    lines += [f"RUN ! git cat-file -e {object_id}" for object_id in [candidate["fix"], *blobs]]
    lines += ["USER root"] if user != "root" else []
    return "\n".join(lines) + "\n"


def set_keys(text: str, values: dict) -> str:
    """Set `key = value` lines in a TOML text. `values` maps a table name to its keys; a key the table lacks
    is added under the table's header. Raises when a value spans lines or the result does not hold the values."""
    lines, table, seen = text.splitlines(), "", set()
    for index, line in enumerate(lines):
        header = re.match(r"^\s*\[+\s*([^\]]+?)\s*\]+\s*(#.*)?$", line)
        if header:
            table = header.group(1)
            continue
        key = re.match(r"^\s*([A-Za-z0-9_-]+)\s*=", line)
        if key and key.group(1) in values.get(table, {}) and (table, key.group(1)) not in seen:
            if line.count('"""') == 1 or line.count("'''") == 1:
                raise RuntimeError(f"task.toml's {key.group(1)} spans several lines; write it on one line")
            lines[index] = f"{key.group(1)} = {json.dumps(values[table][key.group(1)])}"
            seen.add((table, key.group(1)))
    for table, keys in values.items():
        missing = [f"{name} = {json.dumps(value)}" for name, value in keys.items() if (table, name) not in seen]
        if missing:
            at = next((i for i, line in enumerate(lines) if re.match(rf"^\s*\[\s*{re.escape(table)}\s*\]", line)), None)
            if at is None:
                raise RuntimeError(f"task.toml has no [{table}] table")
            lines[at + 1:at + 1] = missing
    result = "\n".join(lines) + "\n"
    parsed = tomllib.loads(result)
    for table, keys in values.items():
        node = parsed
        for part in table.split("."):
            node = node[part]
        if any(node.get(name) != value for name, value in keys.items()):
            raise RuntimeError(f"could not set [{table}] in task.toml")
    return result


def minimal_task_toml(with_suite: bool, user: str) -> str:
    def evaluator(evaluator_id: str) -> str:
        return (f'\n[[metadata.relai.evaluators]]\nid = "{evaluator_id}"\ntype = "code"\nmethod = "exact"\n'
                'criterion = "TODO"\nmin_score = 0.0\nmax_score = 1.0\n')
    return ('[task]\nname = "TODO"\n\n[agent]\ntimeout_sec = 2400\nnetwork_mode = "no-network"\n'
            + (f"user = {json.dumps(user)}\n" if user != "root" else "") + '\n[verifier]\n'
            'timeout_sec = 1800\n\n[metadata.relai]\nid = "TODO"\nbehavior = "TODO"\ncovers = []\n'
            'split = "development"\nprohibition = false\nagent_neutral = true\n\n[metadata.relai.coding]\n'
            'source = "pr"\nrequest = "verbatim"\nrepo = "TODO"\nworkspace = "TODO"\nprimary = "fixes-the-bug"\n'
            + evaluator("fixes-the-bug") + evaluator("tests-untouched")
            + (evaluator("no-regressions") if with_suite else ""))


def scaffold(relai_dir: Path, key: str, candidate_id: str, task_id: str, like: Path | None,
             verifier: Path, quiet: bool = False) -> tuple[int, str]:
    """Write one task; returns (exit code, report). Raises RuntimeError and leaves nothing behind when the task
    cannot be written."""
    args = argparse.Namespace(key=key)
    if not TASK_ID_RE.match(task_id):
        raise RuntimeError(f"{task_id!r} is not a task id (lowercase letters, digits, dots, dashes, underscores)")
    final = relai_dir / "tests" / task_id
    if final.exists():
        raise RuntimeError(f"{final} already exists; scaffold.py writes only a new task")
    profile, problems = load_profile(relai_dir, args.key)
    if problems:
        raise RuntimeError("; ".join(problems))
    with record(relai_dir, args.key, write=False) as data:
        for entry in data["candidates"]:
            if entry["id"] == candidate_id:
                candidate = dict(entry)
                break
        else:
            raise RuntimeError(f"no candidate {candidate_id!r} in the record of {data['repo']}")
    tests = [path for path in candidate["tests"] if path not in candidate["deleted_tests"]
             and is_test_path(path, profile["replay_globs"])]
    if not tests or not profile.get("replay"):
        raise RuntimeError("the profile needs a replay command, and the candidate a test file its replay_globs match")
    (relai_dir / "tests").mkdir(parents=True, exist_ok=True)
    task = Path(tempfile.mkdtemp(prefix=f".{task_id}-", dir=relai_dir / "tests"))
    try:
        git_dir = source_repo(relai_dir, args.key, fetch=False)
        scratch = bundle(git_dir, candidate["start"], task / "environment" / "repo.bundle")
        blobs = new_blobs(git_dir, scratch, candidate)
        shutil.rmtree(scratch.parent, ignore_errors=True)
        write(task / "environment" / "Dockerfile", dockerfile(relai_dir, args.key, profile, candidate, blobs))
        patch = subprocess.run(["git", "diff", *PATCH_OPTIONS, candidate["start"], candidate["fix"], "--",
                                *candidate["sources"]], cwd=git_dir, capture_output=True)
        if patch.returncode != 0:
            raise RuntimeError(f"git diff failed: {patch.stderr.decode(errors='replace').strip()[-400:]}")
        (task / "solution").mkdir(parents=True, exist_ok=True)
        (task / "solution" / "fix.patch").write_bytes(patch.stdout)
        write(task / "solution" / "solve.sh", "#!/bin/bash\nset -euo pipefail\n"
              f"cd {shlex.quote(profile['workspace'])}\n"
              'git apply --whitespace=nowarn "$(dirname "$0")/fix.patch"\n', 0o755)
        for path in tests:
            target = task / "tests" / "hidden" / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(subprocess.run(["git", "show", f"{candidate['fix']}:{path}"], cwd=git_dir,
                                              capture_output=True, check=True).stdout)
        for name in ("coding_checks.py", "test.sh"):
            shutil.copy2(verifier / name, task / "tests" / name)
        suite = (profile["commands"].get("test") or {})
        if like:
            params = {name: value for name, value in load_json(like / "tests" / "params.json").items()
                      if name not in PER_TASK_PARAMS}
            shutil.copy2(like / "tests" / "verify.py", task / "tests" / "verify.py")
            if (like / "tests" / "judges").is_dir():
                shutil.copytree(like / "tests" / "judges", task / "tests" / "judges")
            toml = (like / "task.toml").read_text(encoding="utf-8")
            first = (load_json(like / "controls" / "controls.json").get("first_command")
                     if (like / "controls" / "controls.json").is_file() else None)
        else:
            params = {"protected": list(profile["test_globs"]), "new_files_ok": list(profile["test_globs"])}
            calls = ['task.protected_untouched("tests-untouched")', 'task.hidden_tests("fixes-the-bug")']
            if suite:
                params["suite"] = {"command": suite["command"], "timeout_sec": suite["timeout_sec"]}
                calls.append('task.suite("no-regressions")')
            write(task / "tests" / "verify.py", "from coding_checks import Task\n\ntask = Task()\n"
                  + "\n".join(calls) + "\ntask.write()\n")
            toml = minimal_task_toml(bool(suite), profile["user"])
            first = {"command": suite["command"], "timeout_sec": suite["timeout_sec"]} if suite else None
        params.update({"workspace": profile["workspace"], "start_commit": candidate["start"], "hidden_tests": {
            "files": {f"hidden/{path}": path for path in tests},
            "command": profile["replay"].replace("{tests}", " ".join(shlex.quote(path) for path in tests)),
            "timeout_sec": profile["replay_timeout_sec"]}})
        missing = [path for path in tests if not is_test_path(path, params.get("protected") or [])]
        params["protected"] = list(params.get("protected") or []) + missing
        write(task / "tests" / "params.json", json.dumps(params, indent=1) + "\n")
        protected = subprocess.run([sys.executable, str(task / "tests" / "coding_checks.py"), "protect", str(git_dir),
                                    candidate["start"], str(task)], capture_output=True, text=True)
        toml = set_keys(toml, {"task": {"name": f"relai/{task_id}"},
                               "metadata.relai": {"id": task_id, "behavior": "TODO", "covers": []},
                               "metadata.relai.coding": {
                                   "repo": args.key, "workspace": profile["workspace"],
                                   "origin": candidate.get("ref") or candidate["id"], "start_commit": candidate["start"],
                                   "fix_commit": candidate["fix"], "fix_date": candidate["fix_date"][:10],
                                   "profile": profile_digest(relai_dir, args.key)}})
        write(task / "task.toml", toml)
        write(task / "controls" / "controls.json",
              json.dumps({**({"first_command": first} if first else {}), "controls": []}, indent=1) + "\n")
        left = LEFT + (["task.toml: split, limits and evaluators are copied from the --like task; check each"]
                       if like else []) + ([f"tests/protected/: `coding_checks.py protect` failed: {protected.stderr.strip()[-300:]}"]
                       if protected.returncode != 0 else [])
        todo = "\n".join(f"- {item}" for item in left)
        rows = "".join(f"| {case['behavior']} | {case['determined_by']} | {case['evidence']} | "
                       f"{case['resolution'] or ''} |\n" for case in candidate["cases"])
        cases = ("\n## Where each graded behavior is determined\n\nFrom `screen.py case`, recorded in "
                 f"`records/eval/screening/{args.key}.json`.\n\n| Behavior | Determined by | Evidence | Resolution |\n"
                 f"| --- | --- | --- | --- |\n{rows}") if candidate["cases"] else ""
        write(task / "instruction.md", "TODO: the developer's request.\n")
        write(task / "README.md", f"# {task_id}\n\nWritten by `scaffold.py` from candidate `{candidate['id']}` of "
              f"`{args.key}`" + (f", sharing files with `{like.name}`" if like else "") + f".\n\nLeft to write:\n\n{todo}\n{cases}")
        with _RENAME_LOCK:
            if final.exists():
                raise RuntimeError(f"{final} already exists; scaffold.py writes only a new task")
            task.rename(final)
        with record(relai_dir, args.key) as data:
            find(data, candidate_id)["task"] = task_id
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        raise RuntimeError(str(exc)) from exc
    finally:
        shutil.rmtree(task, ignore_errors=True)
    summary = (f"wrote {final}" + (f", sharing files with {like.name}" if like else "")
               + "\nleft to write:\n" + "\n".join(f"  {item}" for item in left))
    if not quiet:
        print(summary)
    return (1 if protected.returncode != 0 else 0), summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("key", help="a key of [coding_evals].repos")
    parser.add_argument("candidate", nargs="+", help="one or more candidate ids in the screening record")
    parser.add_argument("--like", help="a validated task from the same repository to copy shared files from")
    parser.add_argument("--verifier", help="the folder holding coding_checks.py and test.sh, when --like is absent")
    parser.add_argument("--id", help="the new task's id, with one candidate (default: <key>--<candidate id>)")
    parser.add_argument("--jobs", type=int, default=DEFAULT_JOBS, help="candidates to scaffold at once (default 4)")
    parser.add_argument("--relai-dir")
    args = parser.parse_args()
    relai_dir = relai_root(args.relai_dir)
    if not REPO_KEY_RE.match(args.key):
        fail(f"{args.key!r} is not a repository key")
    if args.id and len(args.candidate) > 1:
        fail("--id names one task; give one candidate with it")
    like = Path(args.like).resolve() if args.like else None
    verifier = like / "tests" if like else Path(args.verifier).resolve() if args.verifier else None
    if verifier is None or not (verifier / "coding_checks.py").is_file() or not (verifier / "test.sh").is_file():
        fail("give --like <a task with tests/coding_checks.py and tests/test.sh> or --verifier <their folder>")
    if like and not (like / "task.toml").is_file():
        fail(f"{like} is not a task directory")
    worst, refused = 0, []
    workers = min(len(args.candidate), max(1, args.jobs or 1))
    if workers > 1:
        try:
            source_repo(relai_dir, args.key, fetch=False)
        except RuntimeError:
            pass

    def build_one(candidate_id: str) -> tuple[str, int | None, str]:
        try:
            code, summary = scaffold(relai_dir, args.key, candidate_id, args.id or f"{args.key}--{candidate_id}",
                                     like, verifier, quiet=True)
            return candidate_id, code, summary
        except RuntimeError as exc:
            return candidate_id, None, f"error: {candidate_id}: {exc}; wrote nothing for {candidate_id}"
        except SystemExit as exc:
            return candidate_id, None, f"{exc}; wrote nothing for {candidate_id}"

    if workers <= 1:
        built = [build_one(candidate_id) for candidate_id in args.candidate]
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            built = list(pool.map(build_one, args.candidate))
    for candidate_id, code, message in built:
        if code is None:
            refused.append(candidate_id)
            print(message, file=sys.stderr)
        else:
            worst = max(worst, code)
            print(message)
    return 2 if refused else worst


if __name__ == "__main__":
    sys.exit(main())
