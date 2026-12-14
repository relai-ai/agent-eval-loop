#!/usr/bin/env python3
"""Screen a repository's history for coding-task candidates, and replay their tests without a model.

Usage:
  python3 relai/bin/screen.py <repo key> inventory [--since DATE] [--until DATE] [--max-files N] [--branch NAME]
          [--no-fetch]
  python3 relai/bin/screen.py <repo key> add --start REV --fix REV [--id ID] [--ref TEXT]
  python3 relai/bin/screen.py <repo key> replay <id> [--attempt REV ...] [--engine docker|podman]
  python3 relai/bin/screen.py <repo key> case <id> --behavior TEXT --determined-by WHERE --evidence TEXT
          [--resolution stated-in-request|case-dropped] [--number N]
  python3 relai/bin/screen.py <repo key> verdict <id> keep|reserve|drop --reason TEXT [--by WHO]
  python3 relai/bin/screen.py <repo key> show <id> | status

The record is relai/records/eval/screening/<key>.json: every candidate with its commits, files, replays,
fairness cases and verdict, so a later round sees what was already screened and why it was dropped.

inventory walks the first-parent history of one branch of [coding_evals].repos[<key>] with git alone, so it
needs no hosting service. The branch is the one the repository's HEAD names now, which for a local checkout
is the branch checked out: name another with --branch. A merge commit's change is from its first parent to the merge; any other
commit's is from its parent to itself (a squash or a direct commit). It keeps a change that touches test
files and other files together, using the profile's test_globs (docs/files.md, *A repository profile*) or
common test paths, and adds only changes the record does not hold yet. A pull request merged by rebasing
several commits has no single commit: record it with `add`, which also takes candidates from sessions.

replay needs the profile's `replay` command, in which {tests} is the test files the fix adds or changes that
match the profile's replay_globs (default: its test_globs; narrow them when those also match fixtures). It
installs the repository at the start commit in a container (network on), or starts from an installed image
repo_profile.py or an earlier replay kept (its docstring says when one is reused), then in fresh containers
with no network runs that command on three kinds of tree, each the start commit with the fix's test files:
  start       no other change; the tests should fail.
  fix         with the fix's other changes; the tests should pass.
  attempt     with the other changes of an earlier attempt (--attempt REV: a pull request's first commit, a
              closed pull request's head). Fetch it into relai/work/screening/<key>/repo.git first, under
              refs/attempts/, which later fetches leave alone.
It runs the fix first. When the fix passes, every other run is stopped after 10 times the fix's run time
(at least 120 s, at most replay_timeout_sec), so tests that hang without the fix do not wait out the full
limit. A run that is stopped is recorded as timed out, which is neither a pass nor a failure. It records
each exit code and keeps the full output under relai/work/screening/<key>/logs/<id>/. An exit code does not
say why tests failed: read the log before relying on it.

case records one behavior the hidden tests would grade and where it is determined: request, docs,
existing-test, start-code, review (first decided in review) or nothing. `verdict keep` refuses (exit 1) while a
case determined by review or nothing has no resolution (the coding-evals skill, sources.md).

Writes only that record and relai/work/screening/. replay runs the repository's own code, only inside
containers, which it removes. Calls no model.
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
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _common import DEFAULT_TEST_GLOBS, REPO_KEY_RE, exit_on_sigterm, fail, is_test_path, load_json, load_profile, relai_root
from controls import find_engine
from repo_profile import branch_tip, checkout, git, installed, source_repo

DETERMINED_BY = ("request", "docs", "existing-test", "start-code", "review", "nothing")
UNDETERMINED = ("review", "nothing")
RESOLUTIONS = ("stated-in-request", "case-dropped")
DECISIONS = ("keep", "reserve", "drop")
STATES = {"keep": "kept", "reserve": "reserved", "drop": "dropped"}
ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
REF_PATTERNS = (re.compile(r"^Merge pull request #(\d+)"), re.compile(r"\(#(\d+)\)\s*$"))
MIN_LIMIT_AFTER_FIX = 120
LIMIT_TIMES_FIX = 10
PATCH_OPTIONS = ("--binary", "--no-ext-diff", "--no-color", "--no-renames", "--unified=3", "--src-prefix=a/",
                 "--dst-prefix=b/")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def record_path(relai_dir: Path, key: str) -> Path:
    return relai_dir / "records" / "eval" / "screening" / f"{key}.json"


@contextmanager
def record(relai_dir: Path, key: str, write: bool = True):
    """The screening record, locked while a command reads or changes it."""
    path = record_path(relai_dir, key)
    lock_path = relai_dir / "work" / "screening" / key / "record.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    import fcntl
    with open(lock_path, "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = load_json(path) if path.is_file() else {"repo": key, "scans": [], "candidates": []}
        yield data
        if write:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def find(data: dict, candidate_id: str) -> dict:
    for candidate in data["candidates"]:
        if candidate["id"] == candidate_id:
            return candidate
    fail(f"no candidate {candidate_id!r} in the record of {data['repo']}")


def test_globs(relai_dir: Path, key: str) -> list[str]:
    profile, problems = load_profile(relai_dir, key)
    if problems:
        fail("; ".join(problems))
    return profile.get("test_globs") or list(DEFAULT_TEST_GLOBS)


def changed(git_dir: Path, start: str, fix: str) -> list[tuple[str, str, int]]:
    """(status, path, changed lines) per file between two commits; a rename counts as its new path."""
    lines = {}
    for row in git("diff", "--numstat", "--no-renames", "-z", start, fix, cwd=git_dir).split("\0"):
        parts = row.split("\t")
        if len(parts) == 3 and parts[2]:
            lines[parts[2]] = sum(int(n) for n in parts[:2] if n.isdigit())
    out, fields = [], git("diff", "--name-status", "--no-renames", "-z", start, fix, cwd=git_dir).split("\0")
    for index in range(0, len(fields) - 1, 2):
        out.append((fields[index][0], fields[index + 1], lines.get(fields[index + 1], 0)))
    return out


def describe(git_dir: Path, start: str, fix: str, globs: list[str]) -> dict:
    files = changed(git_dir, start, fix)
    return {"tests": sorted(path for _, path, _ in files if is_test_path(path, globs)),
            "deleted_tests": sorted(path for status, path, _ in files if status == "D" and is_test_path(path, globs)),
            "sources": sorted(path for _, path, _ in files if not is_test_path(path, globs)),
            "lines": sum(count for _, _, count in files)}


def reference(subject: str) -> str | None:
    for pattern in REF_PATTERNS:
        if match := pattern.search(subject):
            return f"#{match.group(1)}"
    return None


def new_candidate(start: str, fix: str, subject: str, date: str, merge: bool, shape: dict, taken: set[str],
                  candidate_id: str | None = None, ref: str | None = None) -> dict:
    ref = ref or reference(subject)
    number = re.fullmatch(r"[#!]?(\d+)", ref or "")
    numbered = f"pr-{number.group(1)}" if number else None
    candidate_id = candidate_id or (numbered if numbered and numbered not in taken else f"c-{fix[:10]}")
    return {"id": candidate_id, "ref": ref, "subject": subject, "start": start, "fix": fix, "fix_date": date[:10],
            "merge_commit": merge, **shape, "state": "inventoried", "replays": {}, "cases": [], "verdict": None}


def inventory(args, relai_dir: Path) -> int:
    globs = test_globs(relai_dir, args.key)
    git_dir = source_repo(relai_dir, args.key, fetch=not args.no_fetch)
    span = [f"--since={args.since}"] if args.since else []
    span += [f"--until={args.until}"] if args.until else []
    branch, head = branch_tip(relai_dir, args.key, git_dir, args.branch)
    log = git("log", "-z", "--first-parent", "--format=%H%x1f%P%x1f%cI%x1f%s", *span, head, cwd=git_dir)
    counts = {"scanned": 0, "added": 0, "already_recorded": 0, "no_tests": 0, "only_tests": 0, "too_many_files": 0}
    with record(relai_dir, args.key) as data:
        known = {candidate["fix"] for candidate in data["candidates"]}
        taken = {candidate["id"] for candidate in data["candidates"]}
        for line in log.split("\0"):
            if not line.strip():
                continue
            fix, parents, date, subject = line.strip("\n").split("\x1f", 3)
            if not parents:
                continue
            counts["scanned"] += 1
            if fix in known:
                counts["already_recorded"] += 1
                continue
            start = parents.split()[0]
            shape = describe(git_dir, start, fix, globs)
            if len(shape["tests"]) == len(shape["deleted_tests"]):
                counts["no_tests"] += 1
            elif not shape["sources"]:
                counts["only_tests"] += 1
            elif args.max_files and len(shape["tests"]) + len(shape["sources"]) > args.max_files:
                counts["too_many_files"] += 1
            else:
                candidate = new_candidate(start, fix, subject, date, len(parents.split()) > 1, shape, taken)
                data["candidates"].append(candidate)
                taken.add(candidate["id"])
                counts["added"] += 1
        data["scans"].append({"at": now(), "branch": branch, "head": head,
                              "since": args.since, "until": args.until, "max_files": args.max_files, **counts})
    print(f"{args.key}: scanned {counts['scanned']} changes on {branch}, added {counts['added']} candidates "
          f"({counts['already_recorded']} already recorded; skipped {counts['no_tests']} with no test change, "
          f"{counts['only_tests']} with only test changes, {counts['too_many_files']} over --max-files)")
    print(f"wrote {record_path(relai_dir, args.key)}")
    return 0


def add(args, relai_dir: Path) -> int:
    globs = test_globs(relai_dir, args.key)
    git_dir = source_repo(relai_dir, args.key, fetch=not args.no_fetch)
    try:
        start, fix = (git("rev-parse", "--verify", f"{rev}^{{commit}}", cwd=git_dir).strip()
                      for rev in (args.start, args.fix))
        git("merge-base", "--is-ancestor", start, fix, cwd=git_dir)
    except RuntimeError as exc:
        fail(f"--start must be a commit the fix descends from ({exc})")
    date, subject = git("log", "-1", "--format=%cI%x1f%s", fix, cwd=git_dir).rstrip("\n").split("\x1f", 1)
    if args.id and not ID_RE.match(args.id):
        fail("--id must be a lowercase slug")
    with record(relai_dir, args.key) as data:
        taken = {candidate["id"] for candidate in data["candidates"]}
        if args.id in taken:
            fail(f"the record already has a candidate {args.id!r}")
        same = [candidate["id"] for candidate in data["candidates"] if (candidate["start"], candidate["fix"]) == (start, fix)]
        if same:
            fail(f"the record already has this range as {same[0]}")
        candidate = new_candidate(start, fix, subject, date, False, describe(git_dir, start, fix, globs), taken,
                                  args.id, args.ref)
        data["candidates"].append(candidate)
    print(f"added {candidate['id']}: {len(candidate['tests'])} test file(s), {len(candidate['sources'])} other file(s)")
    return 0


def variant_tree(git_dir: Path, candidate: dict, rev: str | None, dest: Path, globs: list[str]) -> str | None:
    """The start commit with the fix's test files and, for a rev, that revision's other changes. Returns why the
    changes did not apply, or None."""
    start, fix = candidate["start"], candidate["fix"]
    checkout(git_dir, start, dest)
    problem = None
    if rev:
        merge_base = subprocess.run(["git", "merge-base", start, rev], cwd=git_dir, capture_output=True, text=True)
        base = merge_base.stdout.strip() or start
        paths = (candidate["sources"] if rev == fix else
                 [path for _, path, _ in changed(git_dir, base, rev)
                  if path not in candidate["tests"] and not is_test_path(path, globs)])
        if paths:
            patch = subprocess.run(["git", "diff", *PATCH_OPTIONS, base, rev, "--", *paths], cwd=git_dir,
                                   capture_output=True)
            if patch.returncode != 0:
                raise RuntimeError(f"git diff failed: {patch.stderr.decode(errors='replace').strip()[-400:]}")
            applied = subprocess.run(["git", "apply", "--3way", "--whitespace=nowarn"], cwd=dest, input=patch.stdout,
                                     capture_output=True)
            if applied.returncode != 0:
                problem = applied.stderr.decode(errors="replace").strip()[-400:] or "git apply failed"
    kept = [path for path in candidate["tests"] if path not in candidate["deleted_tests"]]
    if kept:
        git("checkout", fix, "--", *kept, cwd=dest)
    for path in candidate["deleted_tests"]:
        (dest / path).unlink(missing_ok=True)
    return problem


def is_file(path: Path) -> bool:
    return path.is_symlink() or path.is_file()


def remove_from(engine, name: str, workspace: str, paths: list[str], with_empty_parents: bool = False) -> None:
    """Delete these workspace paths in the container; with_empty_parents also drops folders that leaves empty,
    so a path that was a folder can become a file."""
    for first in range(0, len(paths), 300):
        quoted = " ".join(shlex.quote(path) for path in paths[first:first + 300])
        script = f"cd {shlex.quote(workspace)} && rm -rf -- {quoted}"
        if with_empty_parents:
            script += f'; for path in {quoted}; do rmdir -p -- "$(dirname -- "$path")" 2>/dev/null; done; true'
        engine.run(name, script)


def removed_paths(tree: Path) -> list[str]:
    status = git("status", "--porcelain", "--no-renames", "-z", cwd=tree).split("\0")
    return [entry[3:] for entry in status if "D" in entry[:2]]


def replay(args, relai_dir: Path) -> int:
    profile, problems = load_profile(relai_dir, args.key)
    if problems or not profile.get("replay"):
        fail("replay needs relai/repos/<key>/profile.toml with a `replay` command"
             + (": " + "; ".join(problems) if problems else ""))
    git_dir = source_repo(relai_dir, args.key, fetch=False)
    with record(relai_dir, args.key, write=False) as data:
        candidate = dict(find(data, args.id))
    variants = [("fix", candidate["fix"]), ("start", None)]
    for rev in args.attempt or []:
        try:
            sha = git("rev-parse", "--verify", f"{rev}^{{commit}}", cwd=git_dir).strip()
        except RuntimeError:
            fail(f"{rev} is not a commit in {git_dir}; fetch it there first, under refs/attempts/")
        variants.append((f"attempt-{sha[:12]}", sha))
    tests = [path for path in candidate["tests"] if path not in candidate["deleted_tests"]
             and is_test_path(path, profile["replay_globs"])]
    if not tests:
        fail(f"none of the test files {args.id} changes matches the profile's replay_globs, so there is nothing "
             "to run")
    command = profile["replay"].replace("{tests}", " ".join(shlex.quote(path) for path in tests))
    workspace, user = profile["workspace"], profile["user"]
    engine = find_engine(args.engine)
    logs = relai_dir / "work" / "screening" / args.key / "logs" / candidate["id"]
    logs.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="relai-screen-"))
    results, image, limit = {}, None, profile["replay_timeout_sec"]
    try:
        image, image_commit, install = installed(engine, relai_dir, args.key, profile, git_dir, candidate["start"])
        if install.get("reused_from"):
            print(f"install: reused the image installed {install['reused_from']}", flush=True)
        tracked = [] if image_commit == candidate["start"] else [
            path for path in git("ls-tree", "-r", "--name-only", "-z", image_commit, cwd=git_dir).split("\0") if path]
        for label, rev in variants:
            tree = scratch / label
            problem = variant_tree(git_dir, candidate, rev, tree, profile["test_globs"])
            result = {"rev": rev or candidate["start"], "applied": problem is None, "exit": None, "seconds": 0.0,
                      "timed_out": False}
            if problem:
                result["detail"] = problem
            else:
                name = engine.start(image, env=profile["env"])
                try:
                    began = time.monotonic()
                    remove_from(engine, name, workspace, [path for path in tracked if not is_file(tree / path)],
                                with_empty_parents=True)
                    engine.copy(name, tree, workspace)
                    remove_from(engine, name, workspace, removed_paths(tree))
                    engine.run(name, f"chown -R {shlex.quote(user)} {shlex.quote(workspace)}")
                    ran = time.monotonic()
                    code, output = engine.run(name, command, user=user, workdir=workspace, timeout=limit)
                    spent = time.monotonic() - ran
                    log = logs / f"{label}.log"
                    log.write_text(output, encoding="utf-8")
                    result.update({"exit": code, "seconds": round(time.monotonic() - began, 1),
                                   "timed_out": code is None, "limit_sec": limit,
                                   "log": log.relative_to(relai_dir).as_posix()})
                    if label == "fix" and code == 0:
                        limit = min(limit, max(MIN_LIMIT_AFTER_FIX, LIMIT_TIMES_FIX * spent))
                finally:
                    engine.remove(name)
            results[label] = result
            shown = ("changes did not apply" if problem else f"timed out at {round(limit)} s" if result["timed_out"]
                     else f"exit {result['exit']}")
            print(f"{label}: {shown} ({result['seconds']} s)", flush=True)
    except RuntimeError as exc:
        fail(str(exc))
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    start_fails = results["start"]["exit"] not in (0, None)
    fix_passes = results["fix"]["exit"] == 0
    with record(relai_dir, args.key) as data:
        stored = find(data, args.id)
        stored["replays"].update(results)
        stored["replayed"] = {"at": now(), "command": command, "start_fails": start_fails, "fix_passes": fix_passes,
                              "start_timed_out": results["start"]["timed_out"]}
        if stored["state"] == "inventoried":
            stored["state"] = "replayed"
    for label, result in results.items():
        if result["timed_out"]:
            print(f"notice: {label} did not finish in {round(result['limit_sec'])} s, so its result is unknown; read "
                  f"{result['log']}. Tests that hang need a deadline before they can grade")
    if not start_fails and not results["start"]["timed_out"]:
        print("notice: the fix's tests do not fail at the start, so they do not show the reported behavior")
    if not fix_passes:
        print("notice: the fix's tests do not pass with the fix here; check the install and the replay command")
    for label, result in results.items():
        if label.startswith("attempt-") and result["exit"] == 0:
            print(f"notice: {label} passes the fix's tests, so they do not catch what was corrected after it")
    return 0 if start_fails and fix_passes else 1


def case(args, relai_dir: Path) -> int:
    if args.determined_by in UNDETERMINED and args.resolution is None:
        print("notice: nothing at the start commit determines this behavior; `verdict keep` needs --resolution")
    entry = {"behavior": args.behavior, "determined_by": args.determined_by, "evidence": args.evidence,
             "resolution": args.resolution}
    with record(relai_dir, args.key) as data:
        cases = find(data, args.id)["cases"]
        if args.number is None:
            cases.append(entry)
        elif 1 <= args.number <= len(cases):
            cases[args.number - 1] = entry
        else:
            fail(f"{args.id} has {len(cases)} case(s)")
        print(f"{args.id}: case {args.number or len(cases)} of {len(cases)} recorded")
    return 0


def verdict(args, relai_dir: Path) -> int:
    with record(relai_dir, args.key) as data:
        candidate = find(data, args.id)
        open_cases = [str(number) for number, entry in enumerate(candidate["cases"], 1)
                      if entry["determined_by"] in UNDETERMINED and not entry["resolution"]]
        if args.decision == "keep" and open_cases:
            print(f"refused: case(s) {', '.join(open_cases)} grade behavior that nothing at the start commit "
                  "determines; resolve each case or drop the candidate (coding-evals sources.md)", file=sys.stderr)
            return 1
        candidate["verdict"] = {"decision": args.decision, "reason": args.reason, "by": args.by, "at": now()}
        candidate["state"] = STATES[args.decision]
    print(f"{args.id}: {candidate['state']}")
    return 0


def show(args, relai_dir: Path) -> int:
    with record(relai_dir, args.key, write=False) as data:
        print(json.dumps(find(data, args.id), indent=2))
    return 0


def status(args, relai_dir: Path) -> int:
    with record(relai_dir, args.key, write=False) as data:
        candidates = data["candidates"]
    states = ("inventoried", "replayed", *STATES.values())
    print(f"{args.key}: {len(candidates)} candidates; "
          + ", ".join(f"{sum(c['state'] == state for c in candidates)} {state}" for state in states))
    for candidate in candidates:
        replayed = candidate.get("replayed")
        start = "" if not replayed else ("times out" if replayed.get("start_timed_out")
                                         else "fails" if replayed["start_fails"] else "passes")
        checks = "" if not replayed else (f" start {start}, "
                                          f"fix {'passes' if replayed['fix_passes'] else 'fails'};")
        reason = f" {candidate['verdict']['reason']}" if candidate["verdict"] else ""
        print(f"  {candidate['id']} [{candidate['state']}] {candidate['fix_date']} {candidate['subject'][:70]};"
              f"{checks}{reason}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("key", help="a key of [coding_evals].repos")
    parser.add_argument("--relai-dir")
    commands = parser.add_subparsers(dest="command", required=True)
    sub = commands.add_parser("inventory")
    sub.add_argument("--since")
    sub.add_argument("--until")
    sub.add_argument("--max-files", type=int)
    sub.add_argument("--branch")
    sub.add_argument("--no-fetch", action="store_true")
    sub = commands.add_parser("add")
    sub.add_argument("--start", required=True)
    sub.add_argument("--fix", required=True)
    sub.add_argument("--id")
    sub.add_argument("--ref")
    sub.add_argument("--no-fetch", action="store_true")
    sub = commands.add_parser("replay")
    sub.add_argument("id")
    sub.add_argument("--attempt", action="append")
    sub.add_argument("--engine")
    sub = commands.add_parser("case")
    sub.add_argument("id")
    sub.add_argument("--behavior", required=True)
    sub.add_argument("--determined-by", required=True, choices=DETERMINED_BY)
    sub.add_argument("--evidence", required=True)
    sub.add_argument("--resolution", choices=RESOLUTIONS)
    sub.add_argument("--number", type=int)
    sub = commands.add_parser("verdict")
    sub.add_argument("id")
    sub.add_argument("decision", choices=DECISIONS)
    sub.add_argument("--reason", required=True)
    sub.add_argument("--by", default="builder")
    commands.add_parser("show").add_argument("id")
    commands.add_parser("status")
    args = parser.parse_args()
    if not REPO_KEY_RE.match(args.key):
        parser.error(f"{args.key!r} is not a repository key")
    if not shutil.which("git"):
        fail("git is not on PATH")
    exit_on_sigterm()
    relai_dir = relai_root(args.relai_dir)
    handlers = {"inventory": inventory, "add": add, "replay": replay, "case": case, "verdict": verdict,
                "show": show, "status": status}
    try:
        return handlers[args.command](args, relai_dir)
    except RuntimeError as exc:
        fail(str(exc))


if __name__ == "__main__":
    sys.exit(main())
