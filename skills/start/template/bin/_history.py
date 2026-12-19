"""Build and verify Git bundles for independent and shared task histories."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path

from _common import file_sha256, json_digest


BUNDLE_CACHE_LIMIT = 256


def git(*args: str, cwd: Path | None = None) -> str:
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:3])} failed: {proc.stderr.strip()[-400:]}")
    return proc.stdout


def link(source: Path, target: Path) -> None:
    try:
        target.hardlink_to(source)
    except OSError:
        shutil.copyfile(source, target)


class History:
    """Only the host-side packer can see other commits. Never copy its object database into an image."""

    def __init__(self, repo: Path, starts: list[str]):
        if not starts or not all(re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", s) for s in starts):
            raise RuntimeError("shared history needs full start commit ids")
        self.repo = repo.resolve()
        self.root = self.repo.parent / "history"
        self.root.mkdir(exist_ok=True)
        try:
            self.base = git("merge-base", "--octopus", *starts, cwd=repo).strip()
        except RuntimeError as exc:
            raise RuntimeError("no common ancestor found, omit --shared-history for independent starts") from exc
        self.starts = set(starts)
        self.bundle = self._pack(self.base)

    def _pack(self, start: str) -> Path:
        import fcntl
        name = self.base if start == self.base else f"{self.base}-{start}"
        path = self.root / f"{name}.bundle"
        checksum = path.with_suffix(".sha256")
        with path.with_suffix(".lock").open("w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if (path.is_file() and not path.is_symlink() and checksum.is_file()
                    and checksum.read_text().strip() == file_sha256(path)):
                return path
            with tempfile.TemporaryDirectory(dir=self.root) as folder:
                scratch = Path(folder)
                algorithm = ["--object-format=sha256"] if len(start) == 64 else []
                git("init", "--quiet", "--bare", *algorithm, cwd=scratch)
                (scratch / "objects/info/alternates").write_text(str(self.repo / "objects") + "\n")
                git("update-ref", "refs/heads/main", start, cwd=scratch)
                exclude = [] if start == self.base else ["^" + self.base]
                output = scratch / "pack.bundle"
                git("bundle", "create", str(output), "refs/heads/main", *exclude, cwd=scratch)
                output.chmod(0o444)
                (scratch / "sha256").write_text(file_sha256(output))
                output.replace(path)
                (scratch / "sha256").replace(checksum)
        return path

    def increment(self, start: str, folder: Path) -> bool:
        if start not in self.starts:
            raise RuntimeError("start is outside the shared batch")
        if start == self.base:
            return False
        git("merge-base", "--is-ancestor", self.base, start, cwd=self.repo)
        link(self._pack(start), folder / "start.bundle")
        return True


def checkout_record(relai_dir: Path, key: str) -> Path:
    return relai_dir / "work" / "screening" / key / "history-image.json"


def checkout_tag(key: str, tag: str) -> bool:
    return bool(re.fullmatch(r"relai-history-" + re.escape(key.lower()) + r":[0-9a-f]{12}", tag))


def checkout_layers(base: str, profile: dict, commit: str) -> list[str]:
    workspace, user = profile["workspace"], profile["user"]
    quoted = shlex.quote(workspace)
    return [base, *(f"ENV {name}={json.dumps(value)}" for name, value in profile["env"].items()),
            "COPY repo.bundle /tmp/repo.bundle",
            f"RUN git clone -b main /tmp/repo.bundle {quoted} && rm /tmp/repo.bundle "
            f"&& git -C {quoted} remote remove origin && chown -R {shlex.quote(user)} {quoted}",
            f"WORKDIR {workspace}", *([f"USER {user}"] if user != "root" else []),
            f'RUN test "$(git rev-parse HEAD)" = {commit}']


def advance(start: str) -> str:
    return ("git fetch --no-tags /tmp/start.bundle refs/heads/main "
            f'&& test "$(git rev-parse FETCH_HEAD)" = {start} '
            "&& git merge-base --is-ancestor HEAD FETCH_HEAD && git reset --hard FETCH_HEAD "
            f'&& test "$(git rev-parse HEAD)" = {start}')


def apply_increment(bare: Path, increment: Path) -> str:
    """Require a single fast-forward of main, with no other refs in either input."""
    before = git("rev-parse", "refs/heads/main", cwd=bare).strip()
    if git("show-ref", cwd=bare).strip() != f"{before} refs/heads/main":
        raise RuntimeError("the shared bundle must contain only refs/heads/main")
    refs = git("bundle", "list-heads", str(increment), cwd=bare).splitlines()
    if len(refs) != 1 or refs[0].split()[1:] != ["refs/heads/main"]:
        raise RuntimeError("the increment must contain only refs/heads/main")
    git("fetch", "--quiet", "--no-tags", "--no-auto-gc", str(increment), "refs/heads/main:refs/heads/main", cwd=bare)
    return git("rev-parse", "refs/heads/main", cwd=bare).strip()


def private_cache_dir(folder: Path, uid: int) -> bool:
    """Ensure folder is a directory owned by uid with no group or world permissions."""
    try:
        if not folder.exists() and not folder.is_symlink():
            folder.mkdir(parents=True, mode=0o700, exist_ok=True)
        info = os.lstat(folder)
        return stat.S_ISDIR(info.st_mode) and info.st_uid == uid and (info.st_mode & 0o077) == 0
    except OSError:
        return False


def bundle_cache_path() -> Path | None:
    uid = os.getuid() if hasattr(os, "getuid") else 0
    candidates = []
    xdg = os.environ.get("XDG_CACHE_HOME")
    if xdg:
        candidates.append(Path(xdg) / "relai")
    try:
        candidates.append(Path.home() / ".cache" / "relai")
    except RuntimeError:
        pass
    candidates.append(Path(tempfile.gettempdir()) / f"relai-{uid}")
    for folder in candidates:
        if private_cache_dir(folder, uid):
            return folder / "bundle-checks.json"
    return None


def read_bundle_cache(cache_file: Path | None) -> dict:
    if cache_file is None:
        return {}
    uid = os.getuid() if hasattr(os, "getuid") else 0
    if not private_cache_dir(cache_file.parent, uid):
        return {}
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(cache_file, flags)
    except OSError:
        return {}
    try:
        with os.fdopen(fd, "r", encoding="utf-8") as handle:
            info = os.fstat(handle.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != uid or (info.st_mode & 0o077) != 0:
                return {}
            loaded = json.load(handle)
            return loaded if isinstance(loaded, dict) else {}
    except (OSError, ValueError):
        return {}


def write_bundle_cache(cache_file: Path | None, cache_key: str, value: list) -> None:
    if cache_file is None:
        return
    uid = os.getuid() if hasattr(os, "getuid") else 0
    if not private_cache_dir(cache_file.parent, uid):
        return
    try:
        if cache_file.exists() or cache_file.is_symlink():
            info = os.lstat(cache_file)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != uid:
                return
        existing = read_bundle_cache(cache_file)
        existing.pop(cache_key, None)
        existing[cache_key] = value
        while len(existing) > BUNDLE_CACHE_LIMIT:
            existing.pop(next(iter(existing)))
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=cache_file.parent,
                                         prefix=".relai-bundle-", delete=False) as temp:
            os.fchmod(temp.fileno(), 0o600)
            json.dump(existing, temp)
            temp_path = Path(temp.name)
        temp_path.replace(cache_file)
    except OSError:
        pass


def nested_eval_state(clone: Path, head: str) -> tuple[list[str], list[str]]:
    """(eval dirs, bundles) in the head's tree: RELAI state and git bundles the workspace would carry."""
    listed = subprocess.run(["git", "-C", str(clone), "ls-tree", "-r", "--name-only", head],
                            capture_output=True, text=True)
    paths = listed.stdout.splitlines()
    names = set(paths)
    eval_dirs = []
    for path in paths:
        if path == "README.md" or path.endswith("/README.md"):
            parent = path[: -len("README.md")]
            if f"{parent}bin/check_task.py" in names:
                text = subprocess.run(["git", "-C", str(clone), "cat-file", "-p", f"{head}:{path}"],
                                      capture_output=True, text=True).stdout
                if text.lstrip().startswith("<!-- relai"):
                    eval_dirs.append(parent.rstrip("/") or ".")
    return eval_dirs, [p for p in paths if p.endswith(".bundle")]


def bundle_contents(bundle: Path, commits: list[str], fixtures: dict | None = None, increment: Path | None = None
                    ) -> tuple[list[str], list[str], list[str], list[str]]:
    """(present, heads, eval dirs, bundles): which of these commits a clone of the bundle contains, its heads,
    and any RELAI state or git bundles in the heads' trees."""
    cache_file = bundle_cache_path()
    cache_key = None
    try:
        identity = file_sha256(bundle) + ("+" + file_sha256(increment) if increment else "")
        cache_key = f"{identity}:{','.join(commits)}"
        if fixtures:
            cache_key += ":" + json_digest(fixtures)
        cached = read_bundle_cache(cache_file).get(cache_key)
        if isinstance(cached, list) and len(cached) == 4:
            return cached[0], cached[1], cached[2], cached[3]
    except (OSError, ValueError, AttributeError):
        cache_key = None
    listed = subprocess.run(["git", "bundle", "list-heads", str(bundle)], capture_output=True, text=True)
    heads = [line.split()[0] for line in listed.stdout.splitlines() if line.strip()]
    with tempfile.TemporaryDirectory(prefix="relai-bundle-check-") as tmp:
        clone = Path(tmp) / "clone"
        ran = subprocess.run(["git", "clone", "-q", "--mirror", str(bundle), str(clone)], capture_output=True, text=True)
        if ran.returncode:
            raise ValueError(f"cannot clone the bundle: {ran.stderr.strip()[-300:]}")
        if increment:
            try:
                heads = [apply_increment(clone, increment.resolve())]
            except RuntimeError as exc:
                raise ValueError(f"cannot apply start.bundle: {exc}") from exc
        for path, entry in (fixtures or {}).items():
            data = subprocess.run(["git", "-C", str(clone), "cat-file", "blob", f"{entry['start']}:{path}"],
                                  capture_output=True)
            if data.returncode or hashlib.sha256(data.stdout).hexdigest() != entry["sha256"]:
                raise ValueError(f"Git fixture {path} is missing or differs from the manifest")
        present = [c for c in commits if subprocess.run(
            ["git", "-C", str(clone), "cat-file", "-e", f"{c}^{{commit}}"], capture_output=True).returncode == 0]
        eval_dirs, bundles = [], []
        for head in heads:
            found = nested_eval_state(clone, head)
            eval_dirs += [d for d in found[0] if d not in eval_dirs]
            bundles += [b for b in found[1] if b not in bundles]
    if cache_key:
        write_bundle_cache(cache_file, cache_key, [present, heads, eval_dirs, bundles])
    return present, heads, eval_dirs, bundles
