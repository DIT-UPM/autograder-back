# SPDX-License-Identifier: AGPL-3.0-or-later
"""The production sandbox: one Docker container per session.

Containers are created from the sandbox image through the Docker API (the `docker` CLI pointed at
`DOCKER_HOST`, a socket proxy in the Compose deployment). Each has no network, no capabilities, no
privilege escalation, a read-only root file system, memory, CPU and process limits, and runs as an
unprivileged user.

The submission lives on a size-limited tmpfs (`/submission`), so student code cannot fill the
host's disk. The grader's folder (`/submission/.grader`: tests and the harness) is a second tmpfs
mounted over it, owned by root and read-only for the student user: nothing a test runs can change,
remove or replace what a later test uses. Both are filled by streaming a tar archive into the
container (`docker exec ... tar -x`), so the grader can itself run in a container and needs no
shared folder with it.

Each command runs with `docker exec` and `timeout` inside the container. At most `output_limit`
bytes of its output are kept; a command that writes more is stopped. The container is removed at
the end, whatever happens.
"""
from __future__ import annotations

import io
import logging
import subprocess
import tarfile
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from ...application.errors import SandboxError
from ...application.ports import Sandbox, SandboxSession
from ...domain.grading import Execution
from ...student import engine

log = logging.getLogger(__name__)

SANDBOX_DIR = "/submission"   # where the submission lives inside the container
SANDBOX_UID = 10001           # the unprivileged user of the sandbox image
LABEL = "grader.sandbox=1"
GRADER_DIR_SIZE = "32m"


def _tar(folder: Path, only: str | None = None, without: str | None = None) -> bytes:
    """An uncompressed tar of `folder`'s contents: only the subfolder `only`, or all but
    `without`."""
    buffer = io.BytesIO()
    root = folder / only if only else folder
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        for path in sorted(root.rglob("*")):
            relative = path.relative_to(root)
            if without and relative.parts[0] == without:
                continue
            tar.add(path, arcname=relative.as_posix(), recursive=False)
    return buffer.getvalue()


class DockerSession(SandboxSession):
    """One ephemeral container with a copy of the submission."""

    def __init__(self, sandbox: DockerSandbox, directory: Path, grader_dir: str) -> None:
        self.sandbox = sandbox
        self.directory = Path(directory).resolve()
        self.grader_dir = grader_dir.strip("/")
        self.name = f"grader-{uuid.uuid4().hex[:12]}"
        self._created = False

    def _docker(self, *args: str, timeout: int = 120,
                **kwargs: Any) -> subprocess.CompletedProcess[Any]:
        return subprocess.run([self.sandbox.docker, *args], capture_output=True,
                              timeout=timeout, **kwargs)

    def start(self) -> None:
        s = self.sandbox
        uid = SANDBOX_UID
        create = [
            "create", "--name", self.name, "--label", LABEL,
            "--network", "none",
            "--memory", s.memory, "--memory-swap", s.memory,
            "--cpus", s.cpus, "--pids-limit", str(s.processes),
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--read-only", "--tmpfs", "/tmp:rw,exec,size=64m",
            "--tmpfs", f"{SANDBOX_DIR}:rw,exec,size={s.disk},uid={uid},gid={uid},mode=0755",
            "--tmpfs", f"{SANDBOX_DIR}/{self.grader_dir}:rw,exec,size={GRADER_DIR_SIZE},mode=0755",
            "--workdir", SANDBOX_DIR, "--user", f"{uid}:{uid}",
            "--env", "HOME=/tmp", "--env", "PYTHONUTF8=1", "--env", "PYTHONIOENCODING=utf-8",
            "--env", "PYTHONDONTWRITEBYTECODE=1",
            s.image, "sleep", "infinity",
        ]
        p = self._docker(*create, text=True)
        if p.returncode != 0:
            raise SandboxError(f"could not create the container: {p.stderr.strip()}")
        self._created = True
        try:
            p = self._docker("start", self.name, text=True)
            if p.returncode != 0:
                raise SandboxError(f"could not start the container: {p.stderr.strip()}")
            # The student's files, as the student user; the grader's folder, as root (it has no
            # capabilities: it can only write to the folder it owns).
            self._untar(_tar(self.directory, without=self.grader_dir), SANDBOX_DIR, str(uid))
            if (self.directory / self.grader_dir).is_dir():
                self._untar(_tar(self.directory, only=self.grader_dir),
                            f"{SANDBOX_DIR}/{self.grader_dir}", "0")
        except BaseException:
            self.remove()
            raise

    def _untar(self, archive: bytes, dest: str, user: str) -> None:
        p = self._docker("exec", "--interactive", "--user", user, self.name,
                         "tar", "-x", "--no-same-owner", "-C", dest, input=archive)
        if p.returncode != 0:
            raise SandboxError(f"could not copy the submission: "
                               f"{p.stderr.decode('utf-8', 'replace').strip()}")

    def remove(self) -> None:
        if self._created:
            self._docker("rm", "--force", "--volumes", self.name, text=True)
            self._created = False

    def _stop_everything(self, _: object) -> None:
        """Kills every process of the student user in the container (not its init)."""
        try:
            self._docker("exec", self.name, "kill", "-9", "-1", timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            log.warning("could not stop the processes in %s", self.name)

    def run(self, command: str, stdin: str | None, timeout: int) -> Execution:
        # `timeout` inside the container kills the student's process; the outer timeout is the
        # safety net in case docker hangs.
        argv = [self.sandbox.docker, "exec", "--interactive", self.name,
                "timeout", "--kill-after=2", str(timeout), "sh", "-c", command]
        ex = engine.run_command(argv, stdin, timeout + 15, limit=self.sandbox.output_limit,
                                stop=self._stop_everything)
        if ex.code in (124, 137) or ex.timed_out:
            return Execution(None, ex.output, ex.error, timed_out=True)
        return Execution(ex.code, ex.output, ex.error, too_much_output=ex.too_much_output)


class DockerSandbox(Sandbox):
    def __init__(self, image: str, memory: str = "256m", cpus: str = "1", processes: int = 128,
                 docker: str = "docker", disk: str = "100m",
                 output_limit: int = engine.OUTPUT_LIMIT) -> None:
        self.image = image
        self.disk = disk
        self.output_limit = output_limit
        self.memory = memory
        self.cpus = cpus
        self.processes = processes
        self.docker = docker

    @contextmanager
    def open(self, folder: Path, grader_dir: str) -> Iterator[SandboxSession]:
        session = DockerSession(self, folder, grader_dir)
        session.start()
        try:
            yield session
        finally:
            session.remove()

    def remove_leftovers(self) -> int:
        """Removes sandbox containers left behind by a grader that died half-way."""
        try:
            p = subprocess.run([self.docker, "ps", "--all", "--quiet", "--filter",
                                f"label={LABEL}"], capture_output=True, text=True, timeout=30)
            ids = p.stdout.split() if p.returncode == 0 else []
            if ids:
                subprocess.run([self.docker, "rm", "--force", "--volumes", *ids],
                               capture_output=True, timeout=120)
            return len(ids)
        except (OSError, subprocess.TimeoutExpired):
            log.warning("could not look for leftover sandbox containers")
            return 0

    def ready(self) -> bool | None:
        """Whether the sandbox image exists (None if Docker cannot be reached)."""
        try:
            p = subprocess.run([self.docker, "image", "inspect", self.image],
                               capture_output=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            return None
        if p.returncode == 0:
            return True
        return (False if b"No such image" in p.stderr or b"not found" in p.stderr.lower()
                else None)
