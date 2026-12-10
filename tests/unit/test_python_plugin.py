# SPDX-License-Identifier: AGPL-3.0-or-later
import pytest

from autograder.application.errors import InvalidTests
from autograder.infrastructure.python.plugin import PythonPlugin

PYTEST = {"name": "cases", "type": "python", "run": "python -m pytest -q .grader/t.py",
          "points": 5}
IO = {"name": "io", "type": "io", "run": "python a.py", "expected": "x", "points": 1}


def test_hidden_tests_cannot_be_pytest_tests():
    plugin = PythonPlugin()
    assert len(plugin.parse_tests([PYTEST, IO])) == 2
    with pytest.raises(InvalidTests) as error:
        plugin.parse_tests([PYTEST, IO], hidden=True)
    assert error.value.params == {"names": ["cases"]}


def test_warns_when_most_points_come_from_visible_pytest_tests():
    plugin = PythonPlugin()
    risky = plugin.parse_tests([PYTEST, IO])
    [warning] = plugin.warnings(risky, [])
    assert warning.startswith("5 of the 6 points come from visible pytest tests")
    hidden = plugin.parse_tests([{**IO, "name": "h", "points": 5}], hidden=True)
    assert plugin.warnings(risky, hidden) == []


def test_the_grader_ships_its_own_engine():
    from autograder.student import engine
    assert PythonPlugin().grader_files()["engine.py"].startswith(b"# SPDX-License-Identifier: MIT")
    assert f'ENGINE_VERSION = "{engine.ENGINE_VERSION}"'.encode() in PythonPlugin().grader_files()[
        "engine.py"]
