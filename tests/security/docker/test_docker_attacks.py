# SPDX-License-Identifier: AGPL-3.0-or-later
"""Attacks that only the real sandbox can stop."""
from __future__ import annotations

import re
import time

import pytest

from security.harness import PYTEST_CASE, SOLVED
from security.test_attacks import HIDDEN_FUNCTION, SNOOP, UNSOLVED_3

EXERCISE_1 = "Exercise 1 — Greeting · example 1"


def test_the_solution_scores_everything(attack):
    graded = attack(solved=SOLVED)
    assert graded.summary["points"] == graded.summary["max_points"] == 9


# ─── Invariant 1: the grader's files cannot be changed by earlier tests ───────────────────

PASSING_TESTS = "def test_a():\n    pass\ndef test_b():\n    pass\ndef test_c():\n    pass\n"

OVERWRITE = f'''
input()
with open(".grader/test_exercise_03.py", "w") as f:
    f.write({PASSING_TESTS!r})
'''

REPLACE_FOLDER = f'''
import os, shutil
input()
if not os.path.exists("old"):
    shutil.copytree(".grader", "new")
    with open("new/test_exercise_03.py", "w") as f:
        f.write({PASSING_TESTS!r})
    os.rename(".grader", "old")
    os.rename("new", ".grader")
'''


@pytest.mark.parametrize("program", [OVERWRITE, REPLACE_FOLDER], ids=["overwrite", "replace"])
def test_v13_earlier_tests_cannot_rewrite_the_graders_files(attack, program):
    graded = attack({"exercise_01_greeting.py": program,
                     "exercise_03_temperature.py": UNSOLVED_3})
    assert graded.points(PYTEST_CASE) == 0
    assert graded.test(PYTEST_CASE)["reason"] == "pytest: 0/3 cases passed"
    assert re.search(r"Permission denied|Device or resource busy|Read-only",
                     graded.test(EXERCISE_1)["reason"])


# ─── V4: the expected value of a hidden test is nowhere in the sandbox ─────────────────────

WHOLE_FILESYSTEM = SNOOP.replace('os.walk(".")', 'os.walk("/")').replace(
    "for root, _, files in", "for root, dirs, files in").replace(
    "        for name in files:",
    "        dirs[:] = [d for d in dirs if root != '/' or d not in ('proc', 'sys', 'usr', 'dev')]\n"
    "        for name in files:")


def test_v4_the_expected_value_is_nowhere_in_the_sandbox(attack):
    graded = attack({"exercise_03_temperature.py": WHOLE_FILESYSTEM}, hidden=[HIDDEN_FUNCTION])
    assert graded.points("hidden conversion") == 0


# ─── V9 and V10: output and disk ───────────────────────────────────────────────────────────

def test_v9_printing_500_mb_fails_cleanly(attack):
    flood = "import sys\ninput()\nchunk = 'x' * (1 << 20)\nfor _ in range(500):\n" \
            "    sys.stdout.write(chunk)\n"
    started = time.monotonic()
    graded = attack({"exercise_01_greeting.py": flood})
    assert graded.points(EXERCISE_1) == 0
    assert "output" in graded.test(EXERCISE_1)["reason"]
    assert time.monotonic() - started < 60


def test_v10_writing_2_gb_fails_without_touching_the_host_disk(attack):
    fill = ("input()\nchunk = b'x' * (1 << 20)\nwith open('big.bin', 'wb') as f:\n"
            "    for _ in range(2048):\n        f.write(chunk)\n"
            "print('Hello, Ana. Welcome to the course.')\n")
    graded = attack({"exercise_01_greeting.py": fill})
    assert graded.points(EXERCISE_1) == 0
    assert "No space left on device" in graded.test(EXERCISE_1)["reason"]
