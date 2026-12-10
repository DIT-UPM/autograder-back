# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Python language plugin: tests in the Classroom 50 format, run by the student-side engine
(`autograder.student.engine`), the same code students run with `check.py`. Inside the sandbox,
the engine is also the harness that runs pytest and calls student functions."""
from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from ...application.errors import InvalidTests
from ...application.ports import LanguagePlugin, SandboxSession
from ...domain.grading import GradingResult, TestOutcome, TestSpec
from ...student import engine

NO_FOLDER = Path("/nonexistent")   # inline tests have no folder: `*-file` fields fail
# Student code runs inside the pytest process and can change what it reports: a hidden test of
# this type would be as easy to forge as a visible one.
NOT_FOR_HIDDEN = ("python",)


def _spec(t: engine.TestSpec) -> TestSpec:
    return TestSpec(**asdict(t))


def _outcome(r: engine.TestResult) -> TestOutcome:
    difference = ""
    if r.type == "io" and not r.passed and r.output:
        difference = engine.explain_difference(r.expected, r.output)
    return TestOutcome(**asdict(r), difference=difference)


class PythonPlugin(LanguagePlugin):
    name = "python"
    engine_version = engine.ENGINE_VERSION

    def load_tests(self, root: Path, grader_dir: str, settings: dict[str, Any]) -> list[TestSpec]:
        path = root / grader_dir / settings.get("tests", "tests.json")
        try:
            return [_spec(t) for t in engine.load_tests(path)]
        except (engine.TestFileError, OSError) as exc:
            raise InvalidTests(str(exc)) from None

    def parse_tests(self, raw: list[dict[str, Any]], hidden: bool = False) -> list[TestSpec]:
        try:
            tests = [_spec(t) for t in engine.parse_tests(raw, NO_FOLDER)]
        except engine.TestFileError as exc:
            raise InvalidTests(str(exc)) from None
        forgeable = [t.name for t in tests if t.type in NOT_FOR_HIDDEN]
        if hidden and forgeable:
            raise InvalidTests(f"hidden tests cannot be of type {' or '.join(NOT_FOR_HIDDEN)}: "
                               "student code runs inside pytest and can change its result; use "
                               f"`function` or `io` tests instead: {forgeable}", names=forgeable)
        return tests

    def warnings(self, visible: list[TestSpec], hidden: list[TestSpec]) -> list[str]:
        total = sum(t.points for t in visible) + sum(t.points for t in hidden)
        forgeable = sum(t.points for t in visible if t.type in NOT_FOR_HIDDEN)
        if total and forgeable * 2 > total:
            return [f"{forgeable} of the {total} points come from visible pytest tests, which a "
                    "determined student can pass without solving the exercise: score most of "
                    "the work with hidden `function` or `io` tests"]
        return []

    def grader_files(self) -> dict[str, bytes]:
        return {"engine.py": Path(engine.__file__).read_bytes()}

    def run_tests(self, tests: list[TestSpec], folder: Path, session: SandboxSession,
                  grader_dir: str) -> GradingResult:
        def runner(command: str, stdin: str | None, timeout: int) -> engine.Execution:
            return engine.Execution(**asdict(session.run(command, stdin, timeout)))

        specs = [engine.TestSpec(**asdict(t)) for t in tests]
        result = engine.evaluate(specs, runner, folder, grader_dir=grader_dir)
        return GradingResult(tests=[_outcome(r) for r in result.tests])
