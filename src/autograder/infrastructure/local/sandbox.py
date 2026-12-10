# SPDX-License-Identifier: AGPL-3.0-or-later
"""A "sandbox" that runs commands on this machine WITHOUT isolating anything. Only for
development and the grader's tests: it refuses to run unless `insecure` is set."""
from __future__ import annotations

import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from ...application.errors import SandboxError
from ...application.ports import Sandbox, SandboxSession
from ...domain.grading import Execution
from ...student import engine


class LocalSession(SandboxSession):
    """Runs in a temporary copy of the folder, so that sessions do not see each other's files."""

    def __init__(self, directory: Path, python: str | None = None) -> None:
        self.directory = Path(directory)
        self._runner = engine.local_runner(self.directory, python)

    def run(self, command: str, stdin: str | None, timeout: int) -> Execution:
        ex = self._runner(command, stdin, timeout)
        return Execution(ex.code, ex.output, ex.error, ex.timed_out, ex.too_much_output)


class LocalSandbox(Sandbox):
    def __init__(self, insecure: bool = False, python: str | None = None) -> None:
        self.insecure = insecure
        self.python = python

    @contextmanager
    def open(self, folder: Path, grader_dir: str) -> Iterator[SandboxSession]:
        """No isolation at all: the grader folder is NOT protected from student code."""
        if not self.insecure:
            raise SandboxError("local sandbox without isolation: set SANDBOX_INSECURE=true if you "
                               "really want to run student code without a container")
        with tempfile.TemporaryDirectory(prefix="grader-local-") as temporary:
            copy = Path(temporary) / "submission"
            shutil.copytree(folder, copy, symlinks=True)
            yield LocalSession(copy, self.python)

    def remove_leftovers(self) -> int:
        return 0

    def ready(self) -> bool | None:
        return True
