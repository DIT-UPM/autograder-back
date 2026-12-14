# SPDX-License-Identifier: AGPL-3.0-or-later
import json
import shutil
import sys
from pathlib import Path

import pytest

from autograder.student import engine

FIXTURES = Path(__file__).parents[1] / "fixtures" / "template_graded_exercise"
TEMPLATE = FIXTURES / "template"


def grade(folder: Path, tests=None) -> engine.Result:
    tests = tests or engine.load_tests(TEMPLATE / ".grader" / "tests.json")
    return engine.evaluate(tests, engine.local_runner(folder, sys.executable), folder)


@pytest.fixture
def submission(tmp_path: Path) -> Path:
    folder = tmp_path / "submission"
    shutil.copytree(TEMPLATE, folder)
    return folder


def test_untouched_template_scores_0(submission):
    r = grade(submission)
    assert (r.points, r.max_points) == (0, 9)


def test_exercise_1_solved_scores_2(submission):
    shutil.copy(FIXTURES / "solution" / "exercise_01_greeting.py", submission)
    assert grade(submission).points == 2


def test_extra_space_fails_and_is_pointed_out(submission):
    text = (FIXTURES / "solution" / "exercise_02_average.py").read_text(encoding="utf-8")
    assert "Average: " in text
    text = text.replace("Average: ", "Average:  ")
    (submission / "exercise_02_average.py").write_text(text, encoding="utf-8")
    r = grade(submission)
    assert r.points == 0
    [average] = [t for t in r.tests if t.name.startswith("Exercise 2")]
    explanation = engine.explain_difference(average.expected, average.output)
    assert "Average:··4.50" in explanation
    assert "column 10" in explanation


def test_complete_solution_scores_9(submission):
    shutil.copytree(FIXTURES / "solution", submission, dirs_exist_ok=True)
    assert grade(submission).points == 9


def _tests(tmp_path: Path, specs: list) -> list:
    path = tmp_path / "t.json"
    path.write_text(json.dumps(specs), encoding="utf-8")
    return engine.load_tests(path)


def test_exact_regex_run_and_setup(tmp_path):
    (tmp_path / "hello.py").write_text("print('  Hello, ' + input() + '  ')\n", encoding="utf-8")
    tests = _tests(tmp_path, [
        {"name": "exact", "type": "io", "run": "python hello.py", "input": "Ana\n",
         "expected": "Hello, Ana", "comparison": "exact", "points": 1},
        {"name": "regex", "type": "io", "run": "python hello.py", "input": "Eva\n",
         "expected": r"^\s*Hello,\s+Eva\b", "comparison": "regex", "points": 2},
        {"name": "run", "type": "run", "run": "python -c 'import sys; sys.exit(3)'",
         "exit-code": 3, "points": 1},
        {"name": "setup fails", "type": "io", "setup": "python -c 'raise SystemExit(1)'",
         "run": "python hello.py", "input": "x\n", "expected": "Hello", "comparison": "included",
         "points": 1},
    ])
    r = grade(tmp_path, tests)
    assert [t.passed for t in r.tests] == [True, True, True, False]
    assert "setup" in r.tests[3].reason
    assert (r.points, r.max_points) == (4, 5)


def test_program_waiting_for_more_input_times_out(tmp_path):
    (tmp_path / "loop.py").write_text("while True:\n    input()\n", encoding="utf-8")
    tests = _tests(tmp_path, [{"name": "t", "type": "io", "run": "python loop.py",
                               "input": "1\n", "expected": "x", "comparison": "included",
                               "timeout": 1, "points": 1}])
    r = grade(tmp_path, tests)
    assert not r.tests[0].passed
    # With the input exhausted input() raises EOFError: the reason reports the error, not a timeout.
    assert "error" in r.tests[0].reason or "took" in r.tests[0].reason


def test_infinite_loop_times_out(tmp_path):
    (tmp_path / "loop.py").write_text("while True:\n    pass\n", encoding="utf-8")
    tests = _tests(tmp_path, [{"name": "t", "type": "run", "run": "python loop.py",
                               "timeout": 1, "points": 1}])
    r = grade(tmp_path, tests)
    assert "took more than 1 s" in r.tests[0].reason


def test_python_splits_points(tmp_path):
    pytest.importorskip("pytest")
    (tmp_path / "test_x.py").write_text(
        "def test_a(): assert True\ndef test_b(): assert True\ndef test_c(): assert False\n"
        "def test_d(): assert True\n", encoding="utf-8")
    (tmp_path / ".grader").mkdir()
    shutil.copy(engine.__file__, tmp_path / ".grader" / "engine.py")
    tests = _tests(tmp_path, [{"name": "pytest", "type": "python",
                               "run": "python -m pytest -q test_x.py", "points": 8}])
    r = grade(tmp_path, tests)
    assert r.tests[0].points == 6 and not r.tests[0].passed
    assert "3/4" in r.tests[0].reason


def test_invalid_tests(tmp_path):
    with pytest.raises(engine.TestFileError):
        _tests(tmp_path, [{"name": "a", "type": "io", "run": "x", "comparison": "similar"}])
    with pytest.raises(engine.TestFileError):
        _tests(tmp_path, [{"name": "a", "type": "run", "run": "x"},
                          {"name": "a", "type": "run", "run": "y"}])
    with pytest.raises(engine.TestFileError):
        _tests(tmp_path, [{"name": "a", "type": "io", "run": "x", "comparison": "exact",
                           "expected-file": "../../etc/passwd"}])


# ─── The harness: `function` and `python` tests ─────────────────────────────────

def _with_engine(folder: Path) -> Path:
    (folder / ".grader").mkdir(exist_ok=True)
    shutil.copy(engine.__file__, folder / ".grader" / "engine.py")
    return folder


FUNCTION = {"name": "f", "type": "function", "run": "lib.py", "function": "half",
            "args": [3], "expected": 1.5, "points": 2}


@pytest.mark.parametrize(("code", "passed", "reason"), [
    ("def half(x):\n    return x / 2\n", True, ""),
    ("def half(x):\n    print(1.5)\n    return 0\n", False, "it returned a different value"),
    ("def half(x):\n    raise ValueError('no')\n", False, "the call failed: ValueError: no"),
    ("def half(x):\n    return {1, 2}\n", False, "the call failed: it returned set"),
    ("def other(x):\n    return x\n", False, "has no function half"),
    ("import sys\ndef half(x):\n    sys.exit(0)\n", False, "the call failed: SystemExit"),
    ("def half(x):\n    while True:\n        pass\n", False, "took more than 1 s"),
])
def test_function_tests(tmp_path, code, passed, reason):
    (_with_engine(tmp_path) / "lib.py").write_text(code, encoding="utf-8")
    tests = _tests(tmp_path, [{**FUNCTION, "timeout": 1}])
    [r] = grade(tmp_path, tests).tests
    assert r.passed is passed and r.points == (2 if passed else 0)
    assert reason in r.reason
    assert r.input == "half(3)" and r.expected == "1.5"


def test_function_output_is_kept_apart_from_the_value(tmp_path):
    (_with_engine(tmp_path) / "lib.py").write_text(
        "def half(x):\n    print('working on', x)\n    return x / 2\n", encoding="utf-8")
    [r] = grade(tmp_path, _tests(tmp_path, [FUNCTION])).tests
    assert r.passed and r.returned == "1.5" and r.output.strip() == "working on 3"


def test_values_are_compared_with_tolerance():
    assert engine.same_value(0.1 + 0.2, 0.3, 1e-9)
    assert not engine.same_value(0.1 + 0.2, 0.3)
    assert engine.same_value([1, {"a": 2.0}], [1.0, {"a": 2}])
    assert not engine.same_value(True, 1) and not engine.same_value(1, True)
    assert not engine.same_value("1", 1) and not engine.same_value([1], [1, 2])


@pytest.mark.parametrize("spec", [
    {**FUNCTION, "run": "../lib.py"},
    {**FUNCTION, "run": "/etc/lib.py"},
    {**FUNCTION, "function": "half; import os"},
    {**FUNCTION, "args": {"x": 3}},
    {key: value for key, value in FUNCTION.items() if key != "expected"},
    {**FUNCTION, "tolerance": -1},
    {**FUNCTION, "expected": float("nan")},
    {"name": "p", "type": "python", "run": "python -m pytest -q && echo ok; rm -rf x"},
    {"name": "p", "type": "python", "run": "bash -c 'pytest'"},
])
def test_invalid_function_and_python_tests(tmp_path, spec):
    with pytest.raises(engine.TestFileError):
        _tests(tmp_path, [spec])


def test_output_is_capped(tmp_path):
    run = engine.local_runner(tmp_path, sys.executable, limit=1000)
    ex = run("python -c \"print('x' * 100000)\"", None, 10)
    assert ex.too_much_output and ex.code is None and len(ex.output) <= 1000
    ex = run("python -c \"print('x' * 10)\"", None, 10)
    assert not ex.too_much_output and ex.code == 0 and ex.output.strip() == "x" * 10


def test_a_command_that_never_ends_is_stopped(tmp_path):
    run = engine.local_runner(tmp_path, sys.executable)
    ex = run("python -c \"import time; time.sleep(30)\"", None, 1)
    assert ex.timed_out and ex.code is None
