# SPDX-License-Identifier: AGPL-3.0-or-later
"""Checking, adding, syncing assignments, and their hidden tests."""
import pytest

from autograder.application.errors import (
    AssignmentNotConfigured,
    AssignmentNotGradable,
    ClassroomNotFound,
    ExternalServiceError,
    HiddenTestNameClash,
    InvalidTests,
    TemplateUnavailable,
)
from unit.fakes import declared, spec


def test_check_rejects_what_cannot_be_graded(world):
    check = world.services.assignments.check
    with pytest.raises(AssignmentNotGradable, match="assignment not found"):
        check.execute("org", "room", "unknown", "org/template", "main")
    world.platform.declare(declared("team", mode="group"))
    with pytest.raises(AssignmentNotGradable, match="individual"):
        check.execute("org", "room", "team", "org/template", "main")
    world.platform.declare(declared("lab"))
    world.workspace.error = ExternalServiceError("down", service="GitHub", status=502)
    with pytest.raises(AssignmentNotGradable, match="could not be loaded"):
        check.execute("org", "room", "lab", "org/template", "main")


def test_check_warns(world):
    world.platform.declare(declared("lab", uses_platform_autograder=True, grading_mode="auto",
                                    max_points=5))
    warnings = world.services.assignments.check.execute("org", "room", "lab", "org/template",
                                                        "main")
    assert len(warnings) == 3
    assert "built-in autograder" in warnings[0] and "manual" in warnings[1]
    assert "expects 5 points but the tests add up to 2" in warnings[2]


def test_put_keeps_hidden_tests_and_watch(world):
    world.configure(hidden_tests=[{"name": "h", "run": "x", "points": 1}], watch_enabled=True)
    saved, warnings = world.services.assignments.put("org", "room", "lab", "org/template-v2")
    assert warnings == [] and saved.template == "org/template-v2"
    assert saved.hidden_tests and saved.watch_enabled


def test_missing_assignments(world):
    with pytest.raises(AssignmentNotConfigured) as error:
        world.services.assignments.get("org", "room", "nope")
    assert error.value.params == {"organization": "org", "classroom": "room",
                                  "assignment": "nope"}
    with pytest.raises(AssignmentNotConfigured):
        world.services.assignments.delete("org", "room", "nope")


def test_sync(world):
    world.platform.declare(
        declared("new"), declared("team", mode="group"), declared("no-template", template=None),
        declared("actions", uses_platform_autograder=True), declared("moved"))
    world.assignments.add(world.assignments.upsert("org", "room", "moved", "org/old", "main", True,
                                                   False))
    world.assignments.upsert("org", "room", "gone", "org/template", "main", True, True)
    sync = world.services.sync_assignments

    preview = {i.assignment: i for i in sync.execute("org", dry_run=True)}
    assert world.assignments.get("org", "room", "new") is None                 # dry run: no change
    items = {i.assignment: i for i in sync.execute("org")}
    assert preview.keys() == items.keys()
    assert items["new"].action == "added"
    assert items["team"].reason == "group assignments are not graded yet"
    assert items["no-template"].reason == "it has no template"
    assert "autograder" in items["actions"].reason
    assert items["moved"].action == "updated"
    assert items["moved"].reason == "template was org/old@main"
    assert world.assignments.get("org", "room", "moved").save_score is False   # options kept
    assert items["gone"].action == "missing"
    assert world.assignments.get("org", "room", "gone") is not None

    items = {i.assignment: i for i in sync.execute("org", remove_missing=True)}
    assert items["gone"].action == "removed"
    assert world.assignments.get("org", "room", "gone") is None
    assert items["new"].action == "unchanged"


def test_sync_of_an_unknown_classroom(world):
    with pytest.raises(ClassroomNotFound,
                       match="classroom nope not found in Fake platform of org"):
        world.services.sync_assignments.execute("org", "nope")


def test_sync_reports_a_platform_failure_as_such(world):
    """GitHub down or an expired token is not a missing classroom: it stays a 502."""
    world.platform.declare(declared("lab"))
    world.platform.reachable = False
    with pytest.raises(ExternalServiceError) as raised:
        world.services.sync_assignments.execute("org", "room")
    assert not isinstance(raised.value, ClassroomNotFound)
    assert raised.value.status == 401


def test_hidden_tests(world):
    world.configure()
    hidden = world.services.hidden_tests
    tests = [{"name": "h1", "run": "x", "points": 2}, {"name": "h2", "run": "y", "points": 1}]
    assert hidden.put("org", "room", "lab", tests) == (tests, 3)
    assert hidden.get("org", "room", "lab") == (tests, 3)
    with pytest.raises(HiddenTestNameClash) as error:
        hidden.put("org", "room", "lab", [{"name": "visible 1", "run": "x"}])
    assert error.value.params == {"names": ["visible 1"]}
    with pytest.raises(InvalidTests):
        hidden.put("org", "room", "lab", [{"name": "no run"}])
    world.workspace.error = ExternalServiceError("down", service="GitHub", status=502)
    with pytest.raises(TemplateUnavailable):
        hidden.put("org", "room", "lab", tests)
    hidden.delete("org", "room", "lab")
    assert hidden.get("org", "room", "lab") == ([], 0)
    assert world.plugin.visible == [spec("visible 1"), spec("visible 2")]


def test_check_passes_on_the_plugins_warnings(world):
    world.platform.declare(declared("lab"))
    world.plugin.visible = [spec("pytest cases", type="python")]
    check = world.services.assignments.check
    assert check.execute("org", "room", "lab", "org/template", "main") == [
        "pytest cases is risky"]
