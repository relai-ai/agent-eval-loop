#!/usr/bin/env python3
"""Coding-agent hooks for RELAI projects. Standard library only.

Usage (the host passes the hook event as JSON on stdin):
  python3 hooks/relai_hook.py guard-frozen [--host claude|codex]   before a file edit
  python3 hooks/relai_hook.py check-edit [--host claude|codex]     after a file edit
  python3 hooks/relai_hook.py resume-context [--host claude|codex] after the host summarizes earlier context
  python3 hooks/relai_hook.py compact-focus                         before Claude Code summarizes earlier context

guard-frozen flags an edit to a frozen test. Claude Code asks the user first; Codex cannot ask
from a hook (its PreToolUse supports only allow or deny), so there the edit goes ahead and the
agent is warned instead. check-edit runs the project's own checkers on the edited test or wiki
page and passes any problems back to the agent.

resume-context and compact-focus serve long improvement work. When the project has improvement
records, resume-context points the agent back to its checkpoint and the `improve` skill after the
host summarizes earlier context, and compact-focus asks Claude Code's summary to keep the current
step. Codex ignores PreCompact output, so it gets only resume-context.

guard-frozen needs only the standard library of any Python 3; check-edit runs the checkers, which need
Python 3.11+. On an older `python3`, check-edit says so once per project (it leaves a marker in
relai/work/) instead of failing silently.

Hooks are a convenience for hosts that support them. The guarantees they serve live in the
project's relai/README.md, its checkers and the skills, which work without them. The hooks do
nothing outside a RELAI project, and fail open: an unexpected error never blocks the user's work.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

HOSTS = ("claude", "codex")
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
PATCH_TOOLS = {"apply_patch"}
PATCH_PATH = re.compile(r"^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+?)\s*$", re.MULTILINE)
JUNK_DIRS = {"__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache", ".tox", ".nox",
             "node_modules", ".venv", "venv", ".git", ".hg", ".svn"}
CHECK_TIMEOUT_SEC = 45
MAX_REPORT_CHARS = 4000
MAX_CHECKPOINT_CHARS = 1500
IMPROVE_RECORDS = ("work/improve/state.json", "records/improve/plan.json", "records/loop/state.json")


def edited_paths(event: dict) -> list[Path]:
    """The files an edit tool call touches, as absolute paths."""
    tool, tool_input = event.get("tool_name"), event.get("tool_input") or {}
    if tool in EDIT_TOOLS:
        raw = [tool_input.get("file_path") or tool_input.get("notebook_path")]
    elif tool in PATCH_TOOLS:
        raw = PATCH_PATH.findall(str(tool_input.get("command") or tool_input.get("patch") or ""))
    else:
        return []
    cwd = Path(event.get("cwd") or ".")
    paths = []
    for item in raw:
        if not item:
            continue
        path = Path(item)
        path = (path if path.is_absolute() else cwd / path).resolve()
        if path not in paths:
            paths.append(path)
    return paths


def relai_dir_of(path: Path) -> Path | None:
    """The installed relai/ directory containing path: an ancestor named relai with bin/ or relai.toml."""
    for parent in path.parents:
        if parent.name == "relai" and ((parent / "bin").is_dir() or (parent / "relai.toml").is_file()):
            return parent
    return None


def task_dir_of(path: Path, relai_dir: Path) -> Path | None:
    """The test holding path: the nearest ancestor under relai/tests or relai/benchmarks with a task.toml."""
    rel = path.relative_to(relai_dir)
    if not rel.parts or rel.parts[0] not in ("tests", "benchmarks"):
        return None
    for parent in [path, *path.parents]:
        if parent == relai_dir:
            return None
        if (parent / "task.toml").is_file():
            return parent
    return None


def frozen_entry(path: Path, relai_dir: Path) -> tuple[str, dict] | None:
    """The frozen.json entry covering path, keyed by the test's path relative to relai/."""
    frozen_file = relai_dir / "frozen.json"
    if not frozen_file.is_file():
        return None
    tests = json.loads(frozen_file.read_text(encoding="utf-8")).get("tests") or {}
    rel = path.relative_to(relai_dir)
    for depth in range(len(rel.parts) - 1, 0, -1):
        key = Path(*rel.parts[:depth]).as_posix()
        if key in tests:
            inside = rel.parts[depth:]
            if inside == ("README.md",) or any(part in JUNK_DIRS for part in inside[:-1]):
                return None
            return key, tests[key]
    return None


def guard_frozen(event: dict, host: str) -> dict | None:
    hits = {}
    for path in edited_paths(event):
        relai_dir = relai_dir_of(path)
        found = relai_dir and frozen_entry(path, relai_dir)
        if found:
            hits.setdefault(found[0], found[1])
    if not hits:
        return None
    if all(entry.get("repair") for entry in hits.values()):
        reasons = "; ".join(f"{key}: {entry['repair'].get('reason', '')}" for key, entry in hits.items())
        context = (f"RELAI: editing a frozen test under an open repair ({reasons}). When done, re-freeze with "
                   "`freeze.py --reason`, record it in relai/decisions.md and get a fresh review.")
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": context}}
    tests = "; ".join(f"{key} (frozen {str(entry.get('frozen_at', '')).split('T')[0] or 'earlier'})"
                      for key, entry in hits.items())
    rule = ("Changing a frozen test changes what its scores mean, so results before and after are no "
            "longer comparable. A justified repair needs a reason recorded with `freeze.py --reason`, a line "
            "in relai/decisions.md and a fresh review (relai/README.md, Fixed rules: Frozen tests). A low score "
            "alone does not show the test is wrong. Once a repair is agreed and recorded in relai/decisions.md, `freeze.py <test> --begin-repair "
            "--reason \"...\"` stops this check asking before each edit until the test is re-frozen.")
    if host == "codex":
        context = (f"RELAI warning: this edit changes a frozen test: {tests} (relai/frozen.json). {rule} "
                   "If the user has not agreed to this repair, tell them now that the test changed, and "
                   "revert the edit if they do not want it.")
        return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": context}}
    reason = f"RELAI: this edit changes a frozen test: {tests} (relai/frozen.json). {rule}"
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "ask",
        "permissionDecisionReason": reason,
        "additionalContext": reason,
    }}


def run_checker(relai_dir: Path, script: str, *args: str) -> str | None:
    """Run the project's own copy of a checker; return its report when it finds errors."""
    checker = relai_dir / "bin" / script
    if not checker.is_file():
        return None
    try:
        result = subprocess.run([sys.executable, str(checker), *args], capture_output=True, text=True,
                                cwd=relai_dir.parent, timeout=CHECK_TIMEOUT_SEC)
    except subprocess.TimeoutExpired:
        command = " ".join(["python3", f"relai/bin/{script}", *args])
        return f"`{command}` did not finish within {CHECK_TIMEOUT_SEC}s, so it was not checked; run it yourself."
    if result.returncode == 0:
        return None
    report = (result.stdout + result.stderr).strip()
    if len(report) > MAX_REPORT_CHARS:
        report = report[:MAX_REPORT_CHARS] + "\n[... truncated; run the command for the full report]"
    command = " ".join(["python3", f"relai/bin/{script}", *args])
    return f"`{command}` reported problems:\n{report}"


def check_edit(event: dict, host: str) -> dict | None:
    tasks_by_relai: dict[Path, list[str]] = {}
    wiki_relais: list[Path] = []
    edited = []
    for path in edited_paths(event):
        relai_dir = relai_dir_of(path)
        if not relai_dir:
            continue
        edited.append(path.relative_to(relai_dir.parent).as_posix())
        task = task_dir_of(path, relai_dir)
        if task:
            task_arg = task.relative_to(relai_dir.parent).as_posix()
            queued = tasks_by_relai.setdefault(relai_dir, [])
            if task_arg not in queued:
                queued.append(task_arg)
        if path.relative_to(relai_dir).parts[:1] == ("wiki",) or (task and path.name == "task.toml"):
            if relai_dir not in wiki_relais:
                wiki_relais.append(relai_dir)
    checks = [(relai_dir, "check_task.py", *task_args, "--no-harbor")
              for relai_dir, task_args in tasks_by_relai.items()]
    checks += [(relai_dir, "check_wiki.py") for relai_dir in wiki_relais]
    reports = [r for r in (run_checker(*key) for key in checks) if r]
    if not reports:
        return None
    context = (f"RELAI checkers report current problems in the test or wiki you edited ({', '.join(edited)}). "
               "Some may predate this edit or belong to work still in progress; fix them before you finish, "
               "or say why they do not apply:\n\n" + "\n\n".join(reports))
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": context}}


def old_python_notice(event: dict, host: str) -> dict | None:
    """Once per RELAI project: the checkers cannot run on this python3, so say so rather than stay silent."""
    for path in edited_paths(event):
        relai_dir = relai_dir_of(path)
        if not relai_dir:
            continue
        marker = relai_dir / "work" / ".hook-python-notice"
        if marker.exists():
            return None
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(f"{sys.executable} {sys.version.split()[0]}\n", encoding="utf-8")
        found = ".".join(map(str, sys.version_info[:3]))
        message = (f"RELAI: the hook's python3 is {found}, and the checkers need Python 3.11+, so edits under relai/ "
                   "are not checked automatically (frozen tests are still guarded). Put Python 3.11+ first on PATH "
                   "as python3, or run relai/bin's checkers yourself with a newer Python. This notice is shown once "
                   "(delete relai/work/.hook-python-notice to see it again).")
        return {"systemMessage": message,
                "hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": message}}
    return None


def improving_relai_dir(event: dict) -> Path | None:
    """The relai/ directory at or above the session's cwd that holds improvement records."""
    cwd = Path(event.get("cwd") or ".").resolve()
    for parent in [cwd, *cwd.parents]:
        relai_dir = parent / "relai"
        if any((relai_dir / rel).is_file() for rel in IMPROVE_RECORDS):
            return relai_dir
    return None


def checkpoint_line(relai_dir: Path) -> str:
    try:
        state = json.loads((relai_dir / "work" / "improve" / "state.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    if not isinstance(state, dict):
        return ""
    parts = [f"{key}: {state[key]}" for key in ("phase", "candidate", "next_step", "updated") if state.get(key)]
    line = "; ".join(str(part) for part in parts)
    if len(line) > MAX_CHECKPOINT_CHARS:
        line = line[:MAX_CHECKPOINT_CHARS] + " [...]"
    return f" The checkpoint records {line}." if line else ""


def resume_context(event: dict, host: str) -> dict | None:
    if event.get("source", "compact") != "compact":
        return None
    relai_dir = improving_relai_dir(event)
    if not relai_dir:
        return None
    context = ("RELAI: earlier context in this session was summarized, and this project has improvement records "
               "under relai/. If improvement work is in progress, re-read "
               "relai/work/improve/state.json and the latest entries in relai/changes.md, then the `improve` skill's "
               "section *At each moment of measured work* and the reference sections it links for the current step, "
               "before acting." + checkpoint_line(relai_dir))
    return {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": context}}


def compact_focus(event: dict, host: str) -> str | None:
    if not improving_relai_dir(event):
        return None
    return ("This project has RELAI improvement records. If improvement work is in progress, the summary keeps: "
            "the current phase, the candidate under work and the next required step; which of its steps (plan, "
            "challenge, confirming the mechanism fires, checking what the comparison can detect, check_candidate.py) "
            "are done or skipped with a reason; the agreed limits and what remains of them; and that the `improve` "
            "skill's section *At each moment of measured work* and the references it links are re-read before the "
            "next step, with relai/work/improve/state.json as the checkpoint.")


HOOKS = {"guard-frozen": guard_frozen, "check-edit": check_edit, "resume-context": resume_context,
         "compact-focus": compact_focus}


def main() -> int:
    args = sys.argv[1:]
    host = "claude"
    if len(args) == 3 and args[1] == "--host" and args[2] in HOSTS:
        host = args[2]
        args = args[:1]
    if len(args) != 1 or args[0] not in HOOKS:
        print(__doc__, file=sys.stderr)
        return 0
    hook = HOOKS[args[0]]
    if hook is check_edit and sys.version_info < (3, 11):
        hook = old_python_notice
    try:
        output = hook(json.load(sys.stdin), host)
    except Exception:
        return 0
    if isinstance(output, str):
        print(output)
    elif output:
        print(json.dumps(output))
    return 0


if __name__ == "__main__":
    sys.exit(main())
