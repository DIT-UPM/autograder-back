# SPDX-License-Identifier: AGPL-3.0-or-later
"""The student-side files in the example assignment are the ones in this repository."""
from pathlib import Path

from autograder import student

SOURCE = Path(student.__file__).parent
TEMPLATE = Path(__file__).parents[1] / "fixtures" / "template_graded_exercise" / "template"


def test_engine_is_identical():
    assert (TEMPLATE / ".grader" / "engine.py").read_bytes() == (SOURCE / "engine.py").read_bytes()


def test_check_is_identical():
    assert (TEMPLATE / "check.py").read_bytes() == (SOURCE / "check.py").read_bytes()


def test_they_are_mit():
    for name in ("engine.py", "check.py"):
        assert (SOURCE / name).read_text(encoding="utf-8").startswith(
            "# SPDX-License-Identifier: MIT\n")
