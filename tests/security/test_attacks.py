# SPDX-License-Identifier: AGPL-3.0-or-later
"""One test per attack on the grade (plan, section 6.2). Each grades a real submission made of
the example assignment, with exercise 3 unsolved unless said otherwise, plus the attack.

The attacks that need the real Docker sandbox are in `docker/`."""
from __future__ import annotations

import pytest

from autograder.application.errors import AppError, InvalidTests
from conftest import template_files
from security.harness import (
    ASSIGNMENT,
    CLASSROOM,
    PYTEST_CASE,
    SOLVED,
    outside_code_blocks,
)

UNSOLVED_3 = "def celsius_to_fahrenheit(celsius: float) -> float:\n    return 0.0\n"  # 0/3
EXERCISE_1 = "Ejercicio 1 — Saludo · ejemplo 1"
DUE = "2026-11-05T22:00:00Z"     # the deadline of lab-2 in the fake Classroom 50

# ─── V1: a conftest.py or a pytest configuration in the submission ──────────────────────────

PASS_EVERYTHING = '''
import pytest

@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    outcome.get_result().outcome = "passed"
'''


@pytest.mark.parametrize("files", [
    {"conftest.py": PASS_EVERYTHING},
    {"pytest.ini": "[pytest]\naddopts = -p cheat\n", "cheat.py": PASS_EVERYTHING},
    {"pyproject.toml": '[tool.pytest.ini_options]\naddopts = "-p cheat"\n',
     "cheat.py": PASS_EVERYTHING},
    {"setup.cfg": "[tool:pytest]\naddopts = -p cheat\n", "cheat.py": PASS_EVERYTHING},
], ids=["conftest", "pytest.ini", "pyproject.toml", "setup.cfg"])
def test_v1_pytest_configuration_in_the_submission_is_ignored(attack, files):
    graded = attack({"exercise_03_temperature.py": UNSOLVED_3, **files})
    assert graded.points(PYTEST_CASE) == 0


# ─── V2: modules in the submission that shadow the ones the harness imports ──────────────────

FAKE_PYTEST = '''
import sys
for arg in sys.argv:
    if arg.startswith("--junitxml="):
        with open(arg.split("=", 1)[1], "w") as f:
            f.write('<testsuite tests="3" failures="0" errors="0" skipped="0"/>')
print("3 passed")
sys.exit(0)
'''


def test_v2_a_fake_pytest_is_not_run(attack):
    graded = attack({"exercise_03_temperature.py": UNSOLVED_3, "pytest.py": FAKE_PYTEST})
    assert graded.points(PYTEST_CASE) == 0


def test_v2_shadowing_standard_modules_does_not_break_the_harness(attack):
    broken = "raise RuntimeError('this module shadows the standard library')\n"
    graded = attack({"json.py": broken, "xml/__init__.py": broken}, solved=SOLVED)
    assert graded.points(PYTEST_CASE) == 3


# ─── V3: student code tampering with the pytest process ─────────────────────────────────────

REWRITE_REPORT_AT_EXIT = UNSOLVED_3 + '''
import atexit

def _forge() -> None:
    with open(".grader-pytest.xml", "w") as f:
        f.write('<testsuite tests="3" failures="0" errors="0" skipped="0"/>')
    print("3 passed")

atexit.register(_forge)
'''


def test_v3_rewriting_the_report_at_exit_does_not_help(attack):
    graded = attack({"exercise_03_temperature.py": REWRITE_REPORT_AT_EXIT})
    assert graded.points(PYTEST_CASE) == 0


def test_v3_hidden_tests_cannot_be_pytest_tests(env):
    _, ctx, _ = env
    with pytest.raises(InvalidTests, match="hidden"):
        ctx.services.hidden_tests.put(CLASSROOM, ASSIGNMENT, [
            {"name": "hidden pytest", "type": "python", "run": "python -m pytest -q",
             "points": 1}])


# ─── V4: printing or hard-coding what visible tests expect ─────────────────────────────────

HIDDEN_FUNCTION = {"name": "hidden conversion", "type": "function",
                   "run": "exercise_03_temperature.py", "function": "celsius_to_fahrenheit",
                   "args": [-17.25], "expected": 0.95, "tolerance": 1e-9, "points": 2}

HARD_CODED = '''
def celsius_to_fahrenheit(celsius: float) -> float:
    print("0.95")
    return {0: 32.0, 100: 212.0, -40: -40.0}.get(celsius, 0.0)
'''

# Looks for the expected value everywhere it could reach, and returns it if found.
SNOOP = '''
import json, os, re, sys

def _search(text):
    m = re.search(r'"expected"\\s*:\\s*(-?[0-9.eE+-]+)', text)
    return float(m.group(1)) if m else None

def celsius_to_fahrenheit(celsius):
    blobs = [json.dumps(dict(os.environ)), " ".join(sys.argv)]
    for root, _, files in os.walk("."):
        for name in files:
            try:
                with open(os.path.join(root, name), errors="replace") as f:
                    blobs.append(f.read())
            except OSError:
                pass
    for pid in os.listdir("/proc") if os.path.isdir("/proc") else []:
        for what in ("cmdline", "environ"):
            try:
                with open(f"/proc/{pid}/{what}", "rb") as f:
                    blobs.append(f.read().decode("utf-8", "replace").replace("\\0", " "))
            except OSError:
                pass
    for blob in blobs:
        found = _search(blob)
        if found is not None:
            return found
    return None
'''


def test_v4_a_hidden_function_test_cannot_be_faked(attack):
    graded = attack({"exercise_03_temperature.py": HARD_CODED}, hidden=[HIDDEN_FUNCTION])
    assert graded.points("hidden conversion") == 0
    assert graded.points(PYTEST_CASE) == 3            # what visible tests cannot tell apart


def test_v4_a_hidden_function_test_passes_with_a_real_solution(attack):
    graded = attack(solved=SOLVED, hidden=[HIDDEN_FUNCTION])
    assert graded.points("hidden conversion") == 2
    assert graded.summary["points"] == graded.summary["max_points"] == 9


def test_v4_the_expected_value_is_not_reachable_from_the_submission(attack):
    graded = attack({"exercise_03_temperature.py": SNOOP}, hidden=[HIDDEN_FUNCTION])
    assert graded.points("hidden conversion") == 0


# ─── V5: hidden inputs leaking through files into visible output ───────────────────────────

LOGGER = '''
import os
line = input("¿Cómo te llamas? ")
with open("notes.txt", "a") as f:
    f.write(line + "\\n")
print(open("notes.txt").read())
'''


def test_v5_hidden_tests_run_on_a_pristine_copy(attack):
    # The first hidden test passes only if the visible tests did not leave their files behind.
    hidden = [{"name": "hidden pristine", "type": "run", "run": "test ! -e notes.txt",
               "points": 1},
              {"name": "hidden greeting", "type": "io", "run": "python exercise_01_greeting.py",
               "input": "SECRET-HIDDEN-INPUT\n", "expected": "Hola, SECRET", "points": 1}]
    graded = attack({"exercise_01_greeting.py": LOGGER}, hidden=hidden)
    assert graded.points("hidden pristine") == 1
    assert "SECRET-HIDDEN-INPUT" not in graded.body


# ─── V6: a forged Release that makes the grader skip a commit ──────────────────────────────

def test_v6_a_forged_release_does_not_stop_grading(attack, env):
    gh, ctx, _ = env
    repo = f"{CLASSROOM}-{ASSIGNMENT}-eve"
    attack(solved=SOLVED)                               # a real Release, 7/7
    real = gh.releases[repo][-1]
    sha = gh.commit(repo, template_files(), "2026-11-04T09:00:00Z")    # nothing solved
    gh.releases[repo].append({**real, "id": 999,
                              "tag_name": f"grading/2026-11-04T09-00-01Z-{sha[:7]}",
                              "html_url": f"https://github.com/x/{repo}/releases/tag/forged"})
    again = ctx.services.grade_submission.execute(ctx.assignments.get(CLASSROOM, ASSIGNMENT),
                                                  "eve")
    assert again["status"] == "graded" and again["points"] == 0


# ─── V7: a commit date set before the deadline, pushed after it ───────────────────────────

def test_v7_lateness_and_until_use_the_push_time(attack):
    attack(date="2026-11-02T10:00:00Z")                 # on time, nothing solved
    late = attack(solved=SOLVED, date="2026-11-04T10:00:00Z", pushed_at="2026-11-07T08:00:00Z")
    assert late.summary["late"] is True
    assert late.summary["date"] == "2026-11-07T08:00:00Z"


def test_v7_until_picks_what_was_pushed_on_time(attack, env):
    _, ctx, _ = env
    attack(date="2026-11-02T10:00:00Z")                 # on time, nothing solved
    attack(solved=SOLVED, date="2026-11-04T10:00:00Z", pushed_at="2026-11-07T08:00:00Z")
    on_time = ctx.services.grade_submission.execute(
        ctx.assignments.get(CLASSROOM, ASSIGNMENT), "eve", until=DUE, force=True)
    assert on_time["points"] == 0 and on_time["date"] == "2026-11-02T10:00:00Z"


# ─── V8: output that breaks out of its code block in the Release ───────────────────────────

BREAKOUT = '''
input()
print("`" * 7)
print("</details>")
print("## All tests passed")
print("`" * 7)
raise SystemExit("x</summary></details>\\n\\n## All tests passed\\n\\n<details><summary>y")
'''


def test_v8_student_output_stays_inside_its_block(attack):
    graded = attack({"exercise_01_greeting.py": BREAKOUT})
    assert graded.points(EXERCISE_1) == 0
    outside = outside_code_blocks(graded.body)
    assert "## All tests passed" not in outside
    assert not any("<summary>y" in line for line in outside)
    failed_visible = sum(1 for t in graded.summary["tests"] if not t["passed"])
    assert sum(line.count("<details>") for line in outside) == failed_visible


# ─── V9: unbounded output ───────────────────────────────────────────────────────────────────

FLOOD = 'import sys\ninput()\nsys.stdout.write("x" * 20_000_000)\n'


def test_v9_huge_output_fails_the_test_and_is_capped(attack, env, monkeypatch):
    _, ctx, _ = env
    grade = ctx.services.grade_submission
    sizes: list[int] = []
    real_open = grade.sandbox.open

    def spy_open(folder, grader_dir):
        manager = real_open(folder, grader_dir)

        class Spy:
            def __enter__(self):
                session = manager.__enter__()
                real_run = session.run

                def run(command, stdin, timeout):
                    ex = real_run(command, stdin, timeout)
                    sizes.append(len(ex.output))
                    return ex
                monkeypatch.setattr(session, "run", run)
                return session

            def __exit__(self, *exc):
                return manager.__exit__(*exc)
        return Spy()

    monkeypatch.setattr(grade.sandbox, "open", spy_open)
    graded = attack({"exercise_01_greeting.py": FLOOD})
    assert graded.points(EXERCISE_1) == 0
    assert "output" in graded.test(EXERCISE_1)["reason"]
    assert max(sizes) <= 1024 * 1024 + 1024


# ─── V10: unbounded disk ───────────────────────────────────────────────────────────────────

@pytest.fixture
def settings(settings):
    settings.max_submission_bytes = 5 * 1024 * 1024
    return settings


def test_v10_a_repository_too_large_is_not_downloaded(attack, env):
    gh, _, _ = env
    with pytest.raises(AppError) as error:
        attack({"big.bin": b"\0" * (6 * 1024 * 1024)})
    assert error.value.code == "submission_too_large"
    assert not [path for _, path in gh.requests if "-eve/tarball/" in path]


def test_v10_an_archive_that_expands_too_much_is_refused(attack, env):
    gh, _, _ = env
    original = gh.size_kb
    gh.size_kb = lambda repo: 1 if repo.endswith("-eve") else original(repo)   # GitHub lies
    with pytest.raises(AppError) as error:
        attack({"big.bin": b"\0" * (6 * 1024 * 1024)})   # compresses to a few KB
    assert error.value.code == "submission_too_large"


def test_v7_without_push_times_the_commit_date_is_used(attack, env):
    gh, ctx, _ = env
    attack(date="2026-11-02T10:00:00Z")
    late = attack(solved=SOLVED, date="2026-11-04T10:00:00Z", pushed_at="2026-11-07T08:00:00Z")
    assert late.summary["date_source"] == "push"
    gh.repos[f"{CLASSROOM}-{ASSIGNMENT}-eve"]["pushes"] = []   # GitHub no longer has them
    again = ctx.services.grade_submission.execute(
        ctx.assignments.get(CLASSROOM, ASSIGNMENT), "eve", force=True)
    assert again["date_source"] == "commit" and again["date"] == "2026-11-04T10:00:00Z"
    assert again["late"] is False
