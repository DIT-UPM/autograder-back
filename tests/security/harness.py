# SPDX-License-Identifier: AGPL-3.0-or-later
"""Helpers for the attack tests."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

import pytest

CLASSROOM, ASSIGNMENT = "grupo-test", "lab-2"
PYTEST_CASE = "Exercise 3 — Temperature · conversions"     # the `python` test, 3 points
SOLVED = ("exercise_01_greeting.py", "exercise_02_average.py", "exercise_03_temperature.py",
          "exercise_04_shopping.py")


def vulnerable(attack: str) -> pytest.MarkDecorator:
    """The attack still works: the test must fail until its fix lands (then remove this)."""
    return pytest.mark.xfail(strict=True, reason=f"{attack} is not fixed yet")


@dataclass
class Graded:
    summary: dict[str, Any]
    body: str

    def test(self, name: str) -> dict[str, Any]:
        found: dict[str, Any] = next(t for t in self.summary["tests"] if t["name"] == name)
        return found

    def points(self, name: str) -> int:
        return int(self.test(name)["points"])


def outside_code_blocks(markdown: str) -> list[str]:
    """The lines of a Markdown text that are not inside a fenced code block (CommonMark: a fence
    closes with at least as many backticks as opened it)."""
    lines, fence = [], 0
    for line in markdown.split("\n"):
        stripped = line.strip()
        if fence:
            m = re.fullmatch(r"(`+)", stripped)
            if m and len(m.group(1)) >= fence:
                fence = 0
            continue
        m = re.match(r"(`{3,})[^`]*$", stripped)
        if m:
            fence = len(m.group(1))
            continue
        lines.append(line)
    return lines
