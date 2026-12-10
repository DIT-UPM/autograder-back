# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from ...domain.grading import GradingResult, TestSpec
from .sandbox import SandboxSession


class LanguagePlugin(ABC):
    """What grading depends on for one language: the test file format, how each test type runs,
    and the student-side files."""

    name: str
    engine_version: str

    @abstractmethod
    def load_tests(self, root: Path, grader_dir: str, settings: dict[str, Any]) -> list[TestSpec]:
        """The visible tests of a template or prepared submission. Raises `InvalidTests`."""

    @abstractmethod
    def parse_tests(self, raw: list[dict[str, Any]], hidden: bool = False) -> list[TestSpec]:
        """Tests given inline (hidden tests): no `*-file` fields. With `hidden`, only the types
        whose verdict student code cannot forge. Raises `InvalidTests`."""

    @abstractmethod
    def warnings(self, visible: list[TestSpec], hidden: list[TestSpec]) -> list[str]:
        """What makes an assignment's score easy to game, for the teacher."""

    @abstractmethod
    def grader_files(self) -> dict[str, bytes]:
        """Files the grader puts in the grader folder of every submission, over the template's
        (the harness that runs inside the sandbox)."""

    @abstractmethod
    def run_tests(self, tests: list[TestSpec], folder: Path, session: SandboxSession,
                  grader_dir: str) -> GradingResult:
        """Runs the tests on a prepared submission inside a sandbox session."""
