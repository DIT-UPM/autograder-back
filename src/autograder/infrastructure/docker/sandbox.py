# SPDX-License-Identifier: AGPL-3.0-or-later
"""The production sandbox: one Docker container per submission.

Containers are created from the sandbox image through the Docker API (the `docker` CLI pointed at
`DOCKER_HOST`, a socket proxy in the Compose deployment). Each has no network, no capabilities, no
privilege escalation, a read-only root file system, memory, CPU and process limits, and runs as an
unprivileged user. The submission is COPIED into it (`docker cp`) instead of bind-mounted, so the
grader can itself run in a container and its work folder can be an ordinary volume. Each command
runs with `docker exec` and `timeout` inside the container. The container is removed at the end,
whatever happens.
"""
from __future__ import annotations

import logging
import subprocess
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from ...application.errors import SandboxError
from ...application.ports import Sandbox, SandboxSession
from ...domain.grading import Execution

log = logging.getLogger(__name__)

SANDBOX_DIR = "/submission"   # where the submission lives inside the container
SANDBOX_USER = "10001:10001"  # the unprivileged user of the sandbox image
LABEL = "grader.sandbox=1"


class DockerSession(SandboxSession):
    """One ephemeral container with a copy of the submission."""

    def __init__(self, sandbox: DockerSandbox, directory: Path) -> None:
        self.sandbox = sandbox
        self.directory = Path(directory).resolve()
        self.name = f"grader-{uuid.uuid4().hex[:12]}"
        self._created = False

    def _docker(self, *args: str, timeout: int = 120,
                **kwargs: Any) -> subprocess.CompletedProcess[Any]:
        return subprocess.run([self.sandbox.docker, *args], capture_output=True,
                              timeout=timeout, **kwargs)

    def start(self) -> None:
        s = self.sandbox
        create = [
            "create", "--name", self.name, "--label", LABEL,
            "--network", "none",
            "--memory", s.memory, "--memory-swap", s.memory,
            "--cpus", s.cpus, "--pids-limit", str(s.processes),
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--read-only", "--tmpfs", "/tmp:rw,exec,size=64m",
            # Anonymous volume: writable by the student code, removed together with the container.
            "--volume", SANDBOX_DIR, "--workdir", SANDBOX_DIR,
            "--user", SANDBOX_USER,
            "--env", "HOME=/tmp", "--env", "PYTHONUTF8=1", "--env", "PYTHONIOENCODING=utf-8",
            "--env", "PYTHONDONTWRITEBYTECODE=1",
            s.image, "sleep", "infinity",
        ]
        p = self._docker(*create, text=True)
        if p.returncode != 0:
            raise SandboxError(f"could not create the container: {p.stderr.strip()}")
        self._created = True
        try:
            # Start BEFORE copying: on start Docker fills the empty volume from the image, which
            # makes /submission belong to the sandbox user. Copying first would leave a non-empty
            # volume that Docker does not fill, with its root owned by root.
            p = self._docker("start", self.name, text=True)
            if p.returncode != 0:
                raise SandboxError(f"could not start the container: {p.stderr.strip()}")
            # The trailing "/." copies the folder's contents, not the folder itself. --archive
            # keeps the owner: the grader runs as the same uid as the sandbox user, so the
            # student code can modify its own files.
            p = self._docker("cp", "--archive", f"{self.directory}/.",
                             f"{self.name}:{SANDBOX_DIR}", text=True)
            if p.returncode != 0:
                raise SandboxError(f"could not copy the submission: {p.stderr.strip()}")
        except BaseException:
            self.remove()
            raise

    def remove(self) -> None:
        if self._created:
            self._docker("rm", "--force", "--volumes", self.name, text=True)
            self._created = False

    def copy_out(self, relative: str, dest: Path) -> None:
        dest.unlink(missing_ok=True)
        self._docker("cp", f"{self.name}:{SANDBOX_DIR}/{relative}", str(dest), text=True)

    def run(self, command: str, stdin: str | None, timeout: int) -> Execution:
        # `timeout` inside the container kills the student's process; the outer timeout is the
        # safety net in case docker hangs.
        cmd = ["exec", "--interactive", self.name,
               "timeout", "--kill-after=2", str(timeout), "sh", "-c", command]
        try:
            p = self._docker(*cmd, input=stdin or "", text=True, encoding="utf-8",
                             errors="replace", timeout=timeout + 15)
        except subprocess.TimeoutExpired:
            return Execution(None, "", "", timed_out=True)
        if p.returncode in (124, 137):
            return Execution(None, p.stdout, p.stderr, timed_out=True)
        return Execution(p.returncode, p.stdout, p.stderr)


class DockerSandbox(Sandbox):
    def __init__(self, image: str, memory: str = "256m", cpus: str = "1", processes: int = 128,
                 docker: str = "docker") -> None:
        self.image = image
        self.memory = memory
        self.cpus = cpus
        self.processes = processes
        self.docker = docker

    @contextmanager
    def open(self, folder: Path) -> Iterator[SandboxSession]:
        session = DockerSession(self, folder)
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
