# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Departamento de Ingeniería de Sistemas Telemáticos (DIT),
#                    Universidad Politécnica de Madrid
"""Test engine: runs the tests of an assignment and scores them.

This file is self-contained (standard library only, Python 3.9+) because it is used in three
places, always with the same code:

* in the grader, which decides each verdict outside the sandbox;
* inside the sandbox, as the harness that runs pytest and calls student functions
  (`python -I -X utf8 .grader/engine.py pytest|call`, with the request on standard input);
* in the repository of each assignment (`.grader/engine.py`), where `check.py` uses it so that
  students can check their exercises on their own computer before submitting.

Tests follow the Classroom 50 format (the array accepted by `gh teacher assignment add --tests`),
with the same semantics as the Classroom 50 built-in autograder (`runner.py`), plus `function`:

* `io`: runs `run` with `input` on standard input and compares standard output with `expected`
  according to `comparison`: `included` (literal substring), `exact` (equal except for leading and
  trailing whitespace) or `regex` (multiline `re.search`).
* `run`: passes if the exit code of `run` is `exit-code` (0 if not given).
* `python`: runs pytest (`run` is `python -m pytest <arguments>`) and splits the points among the
  cases that pass. pytest runs isolated: no configuration, `conftest.py` or plugins from the
  submission, and no module of the submission can shadow one pytest imports.
* `function`: calls `function` from the file `run` with `args` and `kwargs` (JSON values) in a
  fresh interpreter, and compares the returned value with `expected` (a JSON value) outside the
  sandbox; numbers may differ by `tolerance`. The expected value never reaches student code.

`setup` runs before `run`; if it fails, the test fails. `timeout` applies to each command
separately (10 s if not given). A command that writes more than `OUTPUT_LIMIT` bytes to standard
output or error is stopped, and its test fails.
"""
from __future__ import annotations

import difflib
import importlib.util
import json
import os
import re
import secrets
import shlex
import signal
import subprocess
import sys
import tempfile
import threading
import traceback
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import IO, Any, Callable, Optional

ENGINE_VERSION = "2.0.0"
DEFAULT_TIMEOUT = 10
MAX_CHARS = 2000
OUTPUT_LIMIT = 1024 * 1024        # bytes of standard output, and of standard error, per command
COMPARISONS = ("included", "exact", "regex")
TYPES = ("io", "run", "python", "function")
GRADER_DIR = ".grader"
PYTEST_COMMANDS = (("python", "-m", "pytest"), ("python3", "-m", "pytest"), ("pytest",))
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")


class TestFileError(ValueError):
    """The test file is not valid."""
    __test__ = False  # not a pytest test class


@dataclass
class TestSpec:
    __test__ = False  # not a pytest test class
    name: str
    type: str
    run: str
    points: int = 0
    setup: str = ""
    input: str = ""
    expected: str = ""            # `function` tests: the expected value as JSON text
    comparison: str = "included"
    timeout: int = DEFAULT_TIMEOUT
    exit_code: int = 0
    function: str = ""
    args: list[Any] = field(default_factory=list)
    kwargs: dict[str, Any] = field(default_factory=dict)
    tolerance: float | None = None


@dataclass
class Execution:
    """What a runner returns after launching a command."""
    code: int | None
    output: str
    error: str = ""
    timed_out: bool = False
    too_much_output: bool = False


# A runner launches a shell command in the submission folder: (command, input, timeout).
Runner = Callable[[str, Optional[str], int], Execution]


@dataclass
class TestResult:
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
    returned: str = ""            # `function` tests: the value returned, as JSON text

    def to_classroom50(self) -> dict[str, Any]:
        """A row of `tests` in result.json (classroom50/result/v1); extra fields are kept."""
        row: dict[str, Any] = {
            "test-name": self.name,
            "passed": self.passed,
            "score": self.points,
            "max-score": self.max_points,
        }
        if not self.passed and self.reason:
            row["detail"] = self.reason
        return row


@dataclass
class Result:
    tests: list[TestResult] = field(default_factory=list)

    @property
    def points(self) -> int:
        return sum(r.points for r in self.tests)

    @property
    def max_points(self) -> int:
        return sum(r.max_points for r in self.tests)

    def to_dict(self) -> dict[str, Any]:
        return {"points": self.points, "max_points": self.max_points,
                "tests": [asdict(r) for r in self.tests]}


# ─── Loading tests ─────────────────────────────────────────────────────────────

def _text_or_file(spec: dict[str, Any], key: str, base: Path) -> str:
    """The value of `key` or the contents of `key-file` (relative to the test file)."""
    if spec.get(key) is not None and spec.get(f"{key}-file") is not None:
        raise TestFileError(f"'{spec['name']}': {key} and {key}-file cannot be used together")
    if spec.get(f"{key}-file") is not None:
        path = (base / spec[f"{key}-file"]).resolve()
        if base.resolve() not in path.parents and path != base.resolve():
            raise TestFileError(f"'{spec['name']}': {key}-file is outside the tests folder")
        if not path.is_file():
            raise TestFileError(f"'{spec['name']}': {spec[f'{key}-file']} does not exist")
        return normalize(path.read_text(encoding="utf-8"))
    value = spec.get(key)
    return value if isinstance(value, str) else ""


def pytest_arguments(run: str) -> list[str]:
    """The arguments of a `python` test's pytest command (`python -m pytest <arguments>`)."""
    try:
        words = shlex.split(run)
    except ValueError as exc:
        raise TestFileError(f"cannot read the command '{run}': {exc}") from None
    if any(re.search(r"[;&|<>`]|\$\(", word) for word in words):
        raise TestFileError(f"'{run}': pytest runs without a shell, so ;, &&, |, > and the like "
                            "cannot be used")
    for prefix in PYTEST_COMMANDS:
        if tuple(words[:len(prefix)]) == prefix:
            return words[len(prefix):]
    raise TestFileError(f"'{run}' is not a pytest command: write `python -m pytest <arguments>`")


def _function_fields(name: str, spec: dict[str, Any]) -> dict[str, Any]:
    run = spec["run"]
    if (Path(run).is_absolute() or ".." in Path(run).parts or not run.endswith(".py")
            or "\\" in run):
        raise TestFileError(f"'{name}': run must be the path of a .py file in the repository")
    function = spec.get("function")
    if not isinstance(function, str) or not IDENTIFIER.match(function):
        raise TestFileError(f"'{name}': function must be the name of a function")
    args, kwargs = spec.get("args", []), spec.get("kwargs", {})
    if not isinstance(args, list) or not isinstance(kwargs, dict):
        raise TestFileError(f"'{name}': args must be an array and kwargs an object")
    if "expected" not in spec:
        raise TestFileError(f"'{name}': expected is missing")
    tolerance = spec.get("tolerance")
    if tolerance is not None and (isinstance(tolerance, bool)
                                  or not isinstance(tolerance, (int, float)) or tolerance < 0):
        raise TestFileError(f"'{name}': tolerance must be a non-negative number")
    try:
        expected = json.dumps(spec["expected"], ensure_ascii=False, allow_nan=False)
        json.dumps([args, kwargs], allow_nan=False)
    except ValueError:
        raise TestFileError(f"'{name}': expected, args and kwargs must be JSON values") from None
    return {"function": function, "args": args, "kwargs": kwargs, "expected": expected,
            "tolerance": None if tolerance is None else float(tolerance)}


def parse_tests(data: object, base: Path) -> list[TestSpec]:
    """Validates an array of Classroom 50 tests (or an object with `tests`) and converts it."""
    if isinstance(data, dict) and "tests" in data:
        data = data["tests"]
    if not isinstance(data, list):
        raise TestFileError("the test file must be an array of tests")
    tests: list[TestSpec] = []
    names: set[str] = set()
    for i, spec in enumerate(data, start=1):
        if not isinstance(spec, dict):
            raise TestFileError(f"test {i} is not an object")
        name = spec.get("name")
        if not isinstance(name, str) or not name.strip():
            raise TestFileError(f"test {i} has no name")
        if name in names:
            raise TestFileError(f"there are two tests named '{name}'")
        names.add(name)
        kind = spec.get("type")
        if kind not in TYPES:
            raise TestFileError(f"'{name}': type must be one of {TYPES}")
        if not isinstance(spec.get("run"), str) or not spec["run"].strip():
            raise TestFileError(f"'{name}': run is missing")
        points = spec.get("points", 0)
        if isinstance(points, bool) or not isinstance(points, int) or points < 0:
            raise TestFileError(f"'{name}': points must be a non-negative integer")
        timeout = spec.get("timeout", 0)
        if isinstance(timeout, bool) or not isinstance(timeout, int) or not 0 <= timeout <= 600:
            raise TestFileError(f"'{name}': timeout must be between 0 and 600")
        comparison = spec.get("comparison", "included")
        if kind == "io" and comparison not in COMPARISONS:
            raise TestFileError(f"'{name}': comparison must be one of {COMPARISONS}")
        if kind == "python":
            try:
                pytest_arguments(spec["run"])
            except TestFileError as exc:
                raise TestFileError(f"'{name}': {exc}") from None
        common: dict[str, Any] = dict(name=name, type=kind, run=spec["run"], points=points,
                      setup=spec.get("setup") or "", timeout=timeout or DEFAULT_TIMEOUT)
        if kind == "function":
            tests.append(TestSpec(**common, **_function_fields(name, spec)))
            continue
        tests.append(TestSpec(
            **common,
            input=_text_or_file(spec, "input", base),
            expected=_text_or_file(spec, "expected", base),
            comparison=comparison,
            exit_code=int(spec.get("exit-code") or 0),
        ))
    return tests


def load_tests(path: Path) -> list[TestSpec]:
    """Reads a test file (JSON). `*-file` paths are relative to its folder."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise TestFileError(f"{path}: invalid JSON ({exc})") from exc
    return parse_tests(data, Path(path).parent)


# ─── Comparison ────────────────────────────────────────────────────────────────

def normalize(text: str | None) -> str:
    """Windows or old Mac line endings → \\n, as Classroom 50 does."""
    return (text or "").replace("\r\n", "\n").replace("\r", "\n")


def compare(output: str, expected: str, comparison: str) -> bool:
    if comparison == "included":
        return expected in output
    if comparison == "exact":
        return output.strip() == expected.strip()
    if comparison == "regex":
        return re.search(expected, output, re.MULTILINE) is not None
    raise ValueError(f"unknown comparison: {comparison}")


def same_value(value: Any, expected: Any, tolerance: float | None = None) -> bool:
    """Whether a returned JSON value equals the expected one; numbers may differ by `tolerance`.
    true is not 1, and 1 equals 1.0."""
    if isinstance(value, bool) or isinstance(expected, bool):
        return type(value) is type(expected) and value == expected
    if isinstance(value, (int, float)) and isinstance(expected, (int, float)):
        return abs(value - expected) <= (tolerance or 0)
    if isinstance(value, list) and isinstance(expected, list):
        return len(value) == len(expected) and all(
            same_value(v, e, tolerance) for v, e in zip(value, expected))
    if isinstance(value, dict) and isinstance(expected, dict):
        return value.keys() == expected.keys() and all(
            same_value(value[k], expected[k], tolerance) for k in expected)
    return type(value) is type(expected) and bool(value == expected)


def truncate(text: str, limit: int = MAX_CHARS) -> str:
    return text if len(text) <= limit else text[:limit] + "\n… (truncated)"


def _visible(line: str) -> str:
    """Makes spaces and tabs visible so that it is clear where a line differs."""
    return line.replace(" ", "·").replace("\t", "→")


def explain_difference(expected: str, output: str) -> str:
    """Where the output differs from what was expected, line by line, with whitespace visible.

    Looks for the chunk of the output that most resembles the expected text (the output usually
    starts with the `input()` prompts, which are not in the expected text) and points out the first
    line that differs and the first column where it differs."""
    expected_lines = expected.strip("\n").split("\n")
    output_lines = output.split("\n")
    if not expected_lines or not expected.strip():
        return ""
    # The window of the output, the same size as the expected text, that most resembles it.
    best, best_start = -1.0, 0
    size = len(expected_lines)
    for start in range(max(1, len(output_lines) - size + 1)):
        window = output_lines[start:start + size]
        similarity = difflib.SequenceMatcher(None, "\n".join(expected_lines),
                                             "\n".join(window)).ratio()
        if similarity > best:
            best, best_start = similarity, start
    window = output_lines[best_start:best_start + size]
    for n, expected_line in enumerate(expected_lines):
        output_line = window[n] if n < len(window) else None
        if output_line is None:
            return (f"Line {n + 1} of the expected output is missing:\n"
                    f"  expected: {_visible(expected_line)}\n  your output ends earlier.")
        if output_line != expected_line:
            col = next((i for i, (a, b) in enumerate(zip(expected_line, output_line)) if a != b),
                       min(len(expected_line), len(output_line)))
            return ("First line that differs (· is a space):\n"
                    f"  expected:    {_visible(expected_line)}\n"
                    f"  your output: {_visible(output_line)}\n"
                    f"               {' ' * col}^ differs at column {col + 1}")
    return "The lines match, but not one after another or with extra lines between them."


# ─── The harness: runs inside the sandbox ──────────────────────────────────────
#
# `python -I -X utf8 .grader/engine.py pytest|call` reads its request (JSON) from standard
# input. `-I` (isolated mode) keeps the submission folder out of `sys.path` while the harness
# starts, so no file of the submission can replace pytest or a standard module. The submission
# folder is added at the END of `sys.path`, only so that tests can import the student's modules.
# The verdict is the last line of standard output, after a one-time nonce the student code does
# not know; the harness then exits at once, so exit hooks registered by student code never run.

def _verdict_writer() -> IO[str]:
    """Standard output as it was before any student code ran."""
    return os.fdopen(os.dup(1), "w", encoding="utf-8")


def _finish(out: IO[str], nonce: str, verdict: dict[str, Any]) -> None:
    sys.stdout.flush()
    sys.stderr.flush()
    out.write(f"\n{nonce} {json.dumps(verdict)}\n")
    out.flush()
    os._exit(0)


def _harness_pytest(request: dict[str, Any], out: IO[str]) -> None:
    for name in ("PYTEST_ADDOPTS", "PYTEST_PLUGINS"):
        os.environ.pop(name, None)
    os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    folder = os.getcwd()
    sys.path.append(folder)
    import pytest

    outcomes: dict[str, bool] = {}

    class Collector:
        def pytest_collectreport(self, report: Any) -> None:
            if report.failed:
                outcomes[report.nodeid] = False

        def pytest_runtest_logreport(self, report: Any) -> None:
            if report.when == "call":
                outcomes[report.nodeid] = outcomes.get(report.nodeid, True) and report.passed
            elif not report.passed:      # an error or a skip in setup or teardown
                outcomes[report.nodeid] = False

    with tempfile.TemporaryDirectory() as empty:
        ini = os.path.join(empty, "pytest.ini")
        with open(ini, "w", encoding="utf-8") as f:
            f.write("[pytest]\n")
        code = pytest.main([*request["args"], "-c", ini, "--rootdir", folder, "--noconftest",
                            "-p", "no:cacheprovider", "--import-mode=importlib"],
                           plugins=[Collector()])
    _finish(out, request["nonce"], {"cases": len(outcomes), "passed": sum(outcomes.values()),
                                    "code": int(code)})


def _harness_call(request: dict[str, Any], out: IO[str]) -> None:
    folder = os.getcwd()
    sys.path.append(folder)
    verdict: dict[str, Any]
    try:
        path = os.path.join(folder, request["file"])
        name = Path(path).stem
        spec = importlib.util.spec_from_file_location(name, path)
        if spec is None or spec.loader is None or not os.path.isfile(path):
            raise FileNotFoundError(f"{request['file']} does not exist")
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        function = getattr(module, request["function"], None)
        if not callable(function):
            raise AttributeError(f"{request['file']} has no function {request['function']}")
        value = function(*request["args"], **request["kwargs"])
        try:
            verdict = {"value": json.loads(json.dumps(value, allow_nan=False))}
        except (TypeError, ValueError):
            verdict = {"error": f"it returned {type(value).__name__} {truncate(repr(value), 200)}"
                                ", which is not a number, text, bool, None, list or dict"}
    except BaseException as exc:
        traceback.print_exc()
        verdict = {"error": f"{type(exc).__name__}: {exc}"}
    _finish(out, request["nonce"], verdict)


def _harness(mode: str) -> None:
    out = _verdict_writer()
    request = json.loads(sys.stdin.read())
    sys.stdin = open(os.devnull, encoding="utf-8")   # noqa: SIM115 - for the student's input()
    if mode == "pytest":
        _harness_pytest(request, out)
    elif mode == "call":
        _harness_call(request, out)
    raise SystemExit(f"unknown harness mode: {mode}")


def _harness_command(grader_dir: str, mode: str) -> str:
    return f"python -I -X utf8 {grader_dir}/engine.py {mode}"


def _ask(runner: Runner, grader_dir: str, mode: str, request: dict[str, Any],
         timeout: int) -> tuple[Execution, dict[str, Any] | None]:
    """Runs the harness. Returns what ran, without the verdict line, and the verdict."""
    nonce = secrets.token_hex(16)
    ex = runner(_harness_command(grader_dir, mode), json.dumps({**request, "nonce": nonce}),
                timeout)
    output, verdict = normalize(ex.output), None
    at = output.rfind(f"\n{nonce} ")
    if at >= 0 and not ex.timed_out and not ex.too_much_output:
        line = output[at + 1:].split("\n", 1)[0]
        try:
            verdict = json.loads(line[len(nonce) + 1:])
        except ValueError:
            verdict = None
        output = output[:at]
    return Execution(ex.code, output, ex.error, ex.timed_out, ex.too_much_output), verdict


# ─── Execution ─────────────────────────────────────────────────────────────────

def _too_much(test: TestSpec) -> str:
    return (f"the program wrote more than {OUTPUT_LIMIT // (1024 * 1024)} MiB of output: does "
            "it have a loop that never ends?")


def _evaluate_python(test: TestSpec, runner: Runner, grader_dir: str) -> TestResult:
    """pytest through the harness, with the points split among the cases."""
    ex, verdict = _ask(runner, grader_dir, "pytest", {"args": pytest_arguments(test.run)},
                       test.timeout)
    base: dict[str, Any] = dict(name=test.name, type="python", max_points=test.points,
                                run=test.run, output=ex.output, error=normalize(ex.error))
    if ex.timed_out:
        return TestResult(passed=False, points=0, reason=f"took more than {test.timeout} s",
                          **base)
    if ex.too_much_output:
        return TestResult(passed=False, points=0, reason=_too_much(test), **base)
    if verdict is None:
        return TestResult(passed=False, points=0,
                          reason=f"pytest did not finish (exit code {ex.code})", **base)
    total, passed_cases = int(verdict["cases"]), int(verdict["passed"])
    if not total:
        return TestResult(passed=False, points=0, reason="pytest found no test cases", **base)
    passed = passed_cases == total
    points = max(0, min(test.points, round(test.points * passed_cases / total)))
    if not passed:
        points = min(points, max(0, test.points - 1))
    return TestResult(passed=passed, points=points,
                      reason=f"pytest: {passed_cases}/{total} cases passed", **base)


def describe_call(test: TestSpec) -> str:
    """The call as Python code: `f(1, 'a', b=2)`."""
    words = [json.dumps(a, ensure_ascii=False) for a in test.args]
    words += [f"{k}={json.dumps(v, ensure_ascii=False)}" for k, v in test.kwargs.items()]
    return f"{test.function}({', '.join(words)})"


def _evaluate_function(test: TestSpec, runner: Runner, grader_dir: str) -> TestResult:
    """Calls the function through the harness; the verdict is decided here, outside it."""
    ex, verdict = _ask(runner, grader_dir, "call",
                       {"file": test.run, "function": test.function, "args": test.args,
                        "kwargs": test.kwargs}, test.timeout)
    base: dict[str, Any] = dict(name=test.name, type="function", max_points=test.points,
                                run=test.run, input=describe_call(test), expected=test.expected,
                                output=ex.output, error=normalize(ex.error),
                                comparison="" if test.tolerance is None
                                else f"± {test.tolerance:g}")
    if ex.timed_out:
        return TestResult(passed=False, points=0,
                          reason=f"took more than {test.timeout} s: is it waiting for input, or "
                                 "does it have a loop that never ends?", **base)
    if ex.too_much_output:
        return TestResult(passed=False, points=0, reason=_too_much(test), **base)
    if verdict is None:
        return TestResult(passed=False, points=0,
                          reason=f"the call did not finish (exit code {ex.code})", **base)
    if "error" in verdict:
        return TestResult(passed=False, points=0, reason=f"the call failed: {verdict['error']}",
                          **base)
    returned = json.dumps(verdict["value"], ensure_ascii=False)
    passed = same_value(verdict["value"], json.loads(test.expected), test.tolerance)
    return TestResult(passed=passed, points=test.points if passed else 0, returned=returned,
                      reason="" if passed else "it returned a different value", **base)


def evaluate_test(test: TestSpec, runner: Runner, directory: Path,
                  grader_dir: str = GRADER_DIR) -> TestResult:
    base: dict[str, Any] = dict(name=test.name, type=test.type, max_points=test.points,
                                run=test.run)
    if test.setup:
        ex = runner(test.setup, None, test.timeout)
        if ex.timed_out or ex.too_much_output or ex.code != 0:
            reason = (f"setup took more than {test.timeout} s" if ex.timed_out
                      else _too_much(test) if ex.too_much_output
                      else f"setup ('{test.setup}') exited with code {ex.code}")
            return TestResult(passed=False, points=0, reason=reason,
                              output=normalize(ex.output), error=normalize(ex.error), **base)
    if test.type == "python":
        return _evaluate_python(test, runner, grader_dir)
    if test.type == "function":
        return _evaluate_function(test, runner, grader_dir)

    ex = runner(test.run, test.input if test.type == "io" else None, test.timeout)
    output, error = normalize(ex.output), normalize(ex.error)
    io_fields: dict[str, Any] = (dict(input=test.input, expected=test.expected,
                                      comparison=test.comparison) if test.type == "io" else {})
    if ex.timed_out:
        return TestResult(passed=False, points=0, output=output, error=error,
                          reason=(f"took more than {test.timeout} s: is it waiting for more input "
                                  "than it is given, or does it have a loop that never ends?"),
                          **io_fields, **base)
    if ex.too_much_output:
        return TestResult(passed=False, points=0, output=output, error=error,
                          reason=_too_much(test), **io_fields, **base)
    if test.type == "run":
        passed = ex.code == test.exit_code
        return TestResult(passed=passed, points=test.points if passed else 0,
                          output=output, error=error,
                          reason=f"exit code {ex.code} (expected {test.exit_code})", **base)
    try:
        passed = compare(output, test.expected, test.comparison)
    except re.error as exc:
        passed, reason = False, f"invalid regular expression in the test: {exc}"
    else:
        if passed:
            reason = ""
        elif ex.code not in (0, None) and error.strip():
            last = error.strip().splitlines()[-1]
            reason = f"the program ended with an error: {last}"
        else:
            reason = "the output does not contain the expected text"
    return TestResult(passed=passed, points=test.points if passed else 0, reason=reason,
                      output=output, error=error, **io_fields, **base)


def evaluate(tests: Sequence[TestSpec], runner: Runner, directory: Path,
             on_finish: Callable[[TestResult], None] | None = None,
             grader_dir: str = GRADER_DIR) -> Result:
    result = Result()
    for test in tests:
        r = evaluate_test(test, runner, Path(directory), grader_dir)
        result.tests.append(r)
        if on_finish:
            on_finish(r)
    return result


# ─── Running commands ──────────────────────────────────────────────────────────

def run_command(command: str | list[str], stdin: str | None, timeout: float, *,
                shell: bool = False, cwd: Path | None = None,
                env: dict[str, str] | None = None, limit: int = OUTPUT_LIMIT,
                stop: Callable[[subprocess.Popen[bytes]], None] | None = None) -> Execution:
    """Runs a command keeping at most `limit` bytes of its standard output and error. If it
    writes more, or takes longer than `timeout`, it is stopped (`stop`, or killing it and its
    process group)."""
    posix = os.name != "nt"
    p = subprocess.Popen(command, shell=shell, cwd=cwd, env=env, stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         start_new_session=posix)

    def kill() -> None:
        if stop:
            stop(p)
        try:
            if posix:
                os.killpg(p.pid, signal.SIGKILL)
            elif p.poll() is None:
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)],
                               capture_output=True, check=False)
        except OSError:
            pass
        p.kill()

    captured: dict[int, list[bytes]] = {1: [], 2: []}
    flooded = threading.Event()

    def pump(stream: IO[bytes], key: int) -> None:
        read = getattr(stream, "read1", stream.read)    # whatever is available, not all of it
        size = 0
        while True:
            chunk = read(65536)
            if not chunk:
                return
            if size < limit:
                captured[key].append(chunk[:limit - size])
            size += len(chunk)
            if size > limit and not flooded.is_set():
                flooded.set()
                kill()

    def feed(stream: IO[bytes]) -> None:
        try:
            stream.write((stdin or "").encode("utf-8"))
            stream.close()
        except OSError:
            pass

    assert p.stdin and p.stdout and p.stderr
    threads = [threading.Thread(target=pump, args=(p.stdout, 1), daemon=True),
               threading.Thread(target=pump, args=(p.stderr, 2), daemon=True),
               threading.Thread(target=feed, args=(p.stdin,), daemon=True)]
    for t in threads:
        t.start()
    timed_out = False
    try:
        p.wait(timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        kill()
        p.wait()
    for t in threads[:2]:
        t.join(2)
        if t.is_alive():         # something the command started still holds the output open
            kill()
            t.join(2)

    def text(key: int) -> str:
        return b"".join(captured[key]).decode("utf-8", "replace")

    too_much = flooded.is_set()
    return Execution(None if timed_out or too_much else p.returncode, text(1), text(2),
                     timed_out=timed_out and not too_much, too_much_output=too_much)


def local_runner(directory: Path, python: str | None = None,
                 limit: int = OUTPUT_LIMIT) -> Runner:
    """Runs commands with a subprocess in `directory`. It does NOT isolate anything: only for
    students on their own computer or for the grader's tests. On the server, use the sandbox.

    With `python`, a command that starts with `python` or `python3` uses that interpreter (on
    Windows `python` is sometimes the Microsoft Store shortcut)."""
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8",
               PYTHONDONTWRITEBYTECODE="1")

    def run(command: str, stdin: str | None, timeout: int) -> Execution:
        if python:
            command = re.sub(r"^python3?(?=\s|$)", lambda _: shlex.quote(python)
                             if os.name != "nt" else f'"{python}"', command.strip())
        return run_command(command, stdin, timeout, shell=True, cwd=directory, env=env,
                           limit=limit)

    return run


if __name__ == "__main__":
    _harness(sys.argv[1] if len(sys.argv) > 1 else "")
