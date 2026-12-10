# SPDX-License-Identifier: AGPL-3.0-or-later
"""Tests, their outcomes and the result of a grading run."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

DEFAULT_TIMEOUT = 10


@dataclass(frozen=True)
class TestSpec:
    """One test, in the Classroom 50 test format."""
    __test__ = False  # not a pytest test class
    name: str
    type: str
    run: str
    points: int = 0
    setup: str = ""
    input: str = ""
    expected: str = ""
    comparison: str = "included"
    timeout: int = DEFAULT_TIMEOUT
    exit_code: int = 0
    function: str = ""            # `function` tests: what to call, with what, and the margin
    args: list[Any] = field(default_factory=list)
    kwargs: dict[str, Any] = field(default_factory=dict)
    tolerance: float | None = None


@dataclass
class TestOutcome:
    """What happened when a test ran."""
    __test__ = False  # not a pytest test class
    name: str
    type: str
    passed: bool
    points: int
    max_points: int
    reason: str = ""
    run: str = ""
    input: str = ""
    expected: str = ""
    output: str = ""
    error: str = ""
    comparison: str = ""
    returned: str = ""      # `function` tests: the value returned, as JSON
    difference: str = ""    # where the output differs from the expected one, if it does


@dataclass
class GradingResult:
    tests: list[TestOutcome] = field(default_factory=list)

    @property
    def points(self) -> int:
        return sum(t.points for t in self.tests)

    @property
    def max_points(self) -> int:
        return sum(t.max_points for t in self.tests)


@dataclass(frozen=True)
class Execution:
    """What running a command in a sandbox returned."""
    code: int | None
    output: str
    error: str = ""
    timed_out: bool = False
    too_much_output: bool = False


def _parse(date: str) -> datetime:
    return datetime.fromisoformat(date.replace("Z", "+00:00"))


def is_late(date: str, deadline: str | None) -> bool | None:
    """Whether a submission dated `date` is after `deadline` (None without a deadline)."""
    if not deadline:
        return None
    return _parse(date) > _parse(deadline)
