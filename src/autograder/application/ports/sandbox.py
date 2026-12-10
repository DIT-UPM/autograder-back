# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from abc import ABC, abstractmethod
from contextlib import AbstractContextManager
from pathlib import Path

from ...domain.grading import Execution


class SandboxSession(ABC):
    """An isolated copy of a submission where commands run."""

    @abstractmethod
    def run(self, command: str, stdin: str | None, timeout: int) -> Execution:
        """Runs a shell command in the submission folder."""

    @abstractmethod
    def copy_out(self, relative: str, dest: Path) -> None:
        """Copies a file the commands produced out of the sandbox."""


class Sandbox(ABC):
    """Where student code runs. Raises `SandboxError` when it cannot."""

    @abstractmethod
    def open(self, folder: Path) -> AbstractContextManager[SandboxSession]:
        """A session with a copy of `folder`, removed when the context ends."""

    @abstractmethod
    def remove_leftovers(self) -> int:
        """Removes sessions left behind by a crash. Returns how many."""

    @abstractmethod
    def ready(self) -> bool | None:
        """Whether sessions can be opened (None if it cannot be told)."""
