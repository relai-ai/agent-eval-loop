"""Container lifecycle and worker capacity for profiling, screening and task validation."""

from __future__ import annotations

import functools
import math
import os
import re
import shutil
import subprocess
import sys
import threading
import uuid
from pathlib import Path

from _common import fail

MAX_JOBS = 8
ASSUMED_CPUS = 2
ASSUMED_MEMORY_MB = 4096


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

    @functools.cached_property
    def info(self) -> tuple[int | None, str]:
        """Read capacity as part of the existing engine availability check."""
        fields = ("{{.Host.CPUs}} {{.Host.MemTotal}} {{.Store.ContainerStore.Running}}" if Path(self.cli).name == "podman"
                  else "{{.NCPU}} {{.MemTotal}} {{.ContainersRunning}}")
        return self.call("info", "--format", fields)

    @functools.cached_property
    def capacity(self) -> tuple[float, float, int] | None:
        """Engine CPUs, memory in MiB and running containers."""
        return self.parse_capacity(*self.info)

    @functools.cached_property
    def scheduling_capacity(self) -> tuple[float, float, int] | None:
        """Keep the previous worker default on engines with different info fields."""
        if Path(self.cli).name == "podman" or self.info[0] != 0:
            return self.parse_capacity(*self.call("info", "--format", "{{.NCPU}} {{.MemTotal}}"))
        return self.capacity

    @staticmethod
    def parse_capacity(code: int | None, out: str) -> tuple[float, float, int] | None:
        try:
            cpu, memory, *running = out.split()
            cpus, mib = float(cpu), float(memory) / (1024 * 1024)
            if code == 0 and all(math.isfinite(n) and n > 0 for n in (cpus, mib)):
                return cpus, mib, int(running[0]) if running else 0
        except ValueError:
            pass
        return None

    @functools.cached_property
    def usage(self) -> tuple[float, float] | None:
        """Sample other containers without collecting names, IDs or command lines."""
        try:
            code, out = self.call("stats", "--no-stream", "--format", "{{.CPUPerc}} {{.MemUsage}}", timeout=3)
        except OSError:
            return None
        if code != 0:
            return None
        cpus = mib = 0.0
        for line in out.splitlines():
            match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)%\s+([0-9]+(?:\.[0-9]+)?)\s*((?:[KMGT]i?)?B)(?:\s*/.*)?",
                                 line.strip(), re.I)
            if not match:
                return None
            cpu, size, unit = match.groups()
            cpus += float(cpu) / 100
            scale = 1024 if "i" in unit.lower() else 1000
            mib += float(size) * scale ** "BKMGT".index(unit[0].upper()) / (1024 * 1024)
        return (cpus, mib) if math.isfinite(cpus) and math.isfinite(mib) else None

    def build(self, context: Path, tag: str, recipe: Path | None = None) -> None:
        code, out = self.call("build", "-t", tag, "-f", str(recipe or context / "Dockerfile"), str(context))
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
        if cli and shutil.which(cli):
            engine = Engine(cli)
            if engine.info[0] == 0 or engine.call("info")[0] == 0:
                return engine
    fail("no running docker- or podman-compatible container engine (name one with --engine)")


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


def worker_limits(settings: dict) -> tuple[float, float]:
    def limit(value, fallback):
        return value if isinstance(value, (float, int)) and value > 0 and math.isfinite(value) else fallback
    return limit(settings.get("cpus"), ASSUMED_CPUS), limit(settings.get("memory_mb"), ASSUMED_MEMORY_MB)


def default_jobs(engine: Engine, settings: dict) -> int:
    if not engine.scheduling_capacity:
        return 1
    cpus, memory, _ = engine.scheduling_capacity
    cpu, mib = worker_limits(settings)
    return int(max(1, min(MAX_JOBS, cpus // cpu, memory // mib)))


def warn_contention(stage: str, workers: int, engine: Engine | None = None,
                    settings: list[dict] | None = None) -> bool:
    """Warn about likely pressure without changing the worker pool or the grading record."""
    if workers < 2:
        return False
    reasons = []
    suggested = workers
    host = os.cpu_count()
    if host:
        if engine is None and workers > host:
            reasons.append(f"{workers} workers on {host} host CPUs")
            suggested = host
        try:
            load = os.getloadavg()[0]
            if load >= host:
                reasons.append(f"One-minute host load is {load:.1f} on {host} CPUs")
        except (AttributeError, OSError):
            pass
    if isinstance(engine, Engine) and engine.capacity:
        cpus, memory, running = engine.capacity
        used = engine.usage if running else None
        limits = [worker_limits(item) for item in settings] if settings else [worker_limits({})] * workers
        for index, (total, unit) in enumerate([(cpus, "CPUs"), (memory, "MiB")]):
            busy = used[index] if used else 0
            peak = 0
            for count, value in enumerate(sorted((pair[index] for pair in limits), reverse=True)[:workers]):
                peak += value
                if peak + busy > total:
                    suggested = min(suggested, count)
            if peak + busy > total:
                reason = f"Estimated peak {peak:g} {unit}"
                if busy:
                    reason += f" plus {busy:.2f} {unit} used by other containers"
                reasons.append(f"{reason} exceeds engine capacity of {total:g} {unit}")
    if not reasons:
        return False
    advice = f"Try --jobs {suggested}" if 0 < suggested < workers else "Try fewer workers or wait for other work to finish"
    print(f"warning: possible resource contention during {stage} with {workers} parallel workers. "
          + ". ".join(reasons) + f". {advice}. Continuing with the requested settings.", file=sys.stderr, flush=True)
    return True
