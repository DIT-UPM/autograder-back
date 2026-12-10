# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Python language plugin: tests in the Classroom 50 format, run by the student-side engine
(`autograder.student.engine`), the same code students run with `check.py`."""
from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from ...application.errors import InvalidTests
from ...application.ports import LanguagePlugin, SandboxSession
from ...domain.grading import GradingResult, TestOutcome, TestSpec
from ...student import engine

NO_FOLDER = Path("/nonexistent")   # inline tests have no folder: `*-file` fields fail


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

    def parse_tests(self, raw: list[dict[str, Any]]) -> list[TestSpec]:
        try:
            return [_spec(t) for t in engine.parse_tests(raw, NO_FOLDER)]
        except engine.TestFileError as exc:
            raise InvalidTests(str(exc)) from None

    def run_tests(self, tests: list[TestSpec], folder: Path,
                  session: SandboxSession) -> GradingResult:
        def runner(command: str, stdin: str | None, timeout: int) -> engine.Execution:
            ex = session.run(command, stdin, timeout)
            if engine.PYTEST_REPORT in command:
                # The engine reads pytest's report from the local folder.
                session.copy_out(engine.PYTEST_REPORT, folder / engine.PYTEST_REPORT)
            return engine.Execution(ex.code, ex.output, ex.error, ex.timed_out)

        specs = [engine.TestSpec(**asdict(t)) for t in tests]
        result = engine.evaluate(specs, runner, folder)
        return GradingResult(tests=[_outcome(r) for r in result.tests])
