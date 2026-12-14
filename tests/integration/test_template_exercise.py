# SPDX-License-Identifier: AGPL-3.0-or-later
"""The example assignment (autograder-template-graded-exercise-python) graded as the service
grades it, with the template's .grader/ and protected files put over the student's: the untouched
template, the reference solution and each partial solution get the scores in
expected_scores.json. And check.py, on a copy of the template, agrees."""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from autograder.domain.submission import Template
from autograder.infrastructure.filesystem.workspace import prepare_folder, read_settings
from autograder.student import engine

FIXTURE = Path(__file__).parents[1] / "fixtures" / "template_graded_exercise"
TEMPLATE = FIXTURE / "template"
SOLUTION = FIXTURE / "solution"
EXPECTED = json.loads((FIXTURE / "expected_scores.json").read_text(encoding="utf-8"))
SUBMISSIONS = {s["name"]: s for s in EXPECTED["submissions"]}

pytest.importorskip("pytest")  # exercise 3 is graded with pytest


def build(folder: Path, submission: dict[str, Any]) -> Path:
    """The student's repository: the template, the solution if it is the base, then the partial
    solution's files."""
    shutil.copytree(TEMPLATE, folder)
    if submission["base"] == "solution":
        shutil.copytree(SOLUTION, folder, dirs_exist_ok=True)
    partial = FIXTURE / "partial" / submission["name"]
    if partial.is_dir():
        shutil.copytree(partial, folder, dirs_exist_ok=True)
    return folder


def grade(folder: Path) -> engine.Result:
    template = Template(repo="DIT-UPM/autograder-template-graded-exercise-python", sha="0" * 40,
                        dir=TEMPLATE, settings=read_settings(TEMPLATE / ".grader"))
    restored = prepare_folder(folder, template, ".grader")
    assert restored == ["data/numbers.txt"]
    tests = engine.load_tests(folder / ".grader" / template.settings["tests"])
    return engine.evaluate(tests, engine.local_runner(folder, sys.executable), folder)


def test_every_partial_solution_has_an_expected_score():
    partials = {p.name for p in (FIXTURE / "partial").iterdir() if p.is_dir()}
    assert partials <= SUBMISSIONS.keys()
    assert {"untouched", "solution"} <= SUBMISSIONS.keys()


def test_the_expected_scores_add_up():
    tests = engine.load_tests(TEMPLATE / ".grader" / "tests.json")
    assert sum(t.points for t in tests) == EXPECTED["max_points"]
    for s in EXPECTED["submissions"]:
        assert set(s["tests"]) == {t.name for t in tests}, s["name"]
        assert sum(s["tests"].values()) == s["points"], s["name"]


def test_the_template_uses_every_test_type():
    tests = engine.load_tests(TEMPLATE / ".grader" / "tests.json")
    assert {t.type for t in tests} == set(engine.TYPES)


@pytest.mark.parametrize("name", SUBMISSIONS)
def test_expected_score(tmp_path, name):
    submission = SUBMISSIONS[name]
    result = grade(build(tmp_path / "submission", submission))
    assert (result.points, result.max_points) == (submission["points"], EXPECTED["max_points"])
    assert {t.name: t.points for t in result.tests} == submission["tests"]


def check(folder: Path) -> tuple[int, str]:
    run = subprocess.run([sys.executable, "check.py"], cwd=folder, capture_output=True,
                         text=True, encoding="utf-8", timeout=120, check=False)
    return run.returncode, run.stdout


@pytest.mark.parametrize(("name", "code"), [("untouched", 1), ("solution", 0)])
def test_check_py_agrees(tmp_path, name, code):
    submission = SUBMISSIONS[name]
    returncode, output = check(build(tmp_path / "submission", submission))
    assert returncode == code, output
    match = re.search(r"(\d+) of (\d+) points", output)
    assert match, output
    assert (int(match[1]), int(match[2])) == (submission["points"], EXPECTED["max_points"])
