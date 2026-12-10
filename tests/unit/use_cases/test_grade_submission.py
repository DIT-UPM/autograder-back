# SPDX-License-Identifier: AGPL-3.0-or-later
import json

import pytest

from autograder.application.errors import GradingError
from autograder.application.messages import HIDDEN_DETAIL
from unit.fakes import declared, spec

HIDDEN = [{"name": "hidden 1", "type": "io", "run": "python a.py", "input": "SECRET-INPUT",
           "expected": "SECRET-EXPECTED", "points": 2}]


def test_grades_publishes_and_queues_the_score(world):
    assignment = world.configure()
    world.code_host.push("room-lab-ana")
    world.plugin.failing = {"visible 2"}
    summary = world.services.grade_submission.execute(assignment, "ana")

    assert summary["status"] == "graded"
    assert (summary["points"], summary["max_points"]) == (1, 2)
    assert summary["commit"] == "a" * 7 and summary["score"] == "pending save"
    [published] = world.code_host.published
    assert published["title"] == "Grading: 1/2 · aaaaaaa"
    assert "visible 2" in published["body"] and "What failed" in published["body"]
    attached = json.loads(world.code_host.attachments[published["url"]]["result.json"])
    assert attached["release"] == published["url"]         # result.json points to its Release
    [score] = world.pending.list_all()
    assert score.record["release"] == published["url"]
    assert score.record["grader"] == {"version": world.services.grade_submission.version,
                                      "engine": "9.9.9", "template": "org/template",
                                      "template_sha": "t" * 40}
    assert score.record["graded_at"] == "2026-11-10T12:00:00Z"   # from the clock
    assert world.workspace.removed == world.workspace.prepared   # the folder is removed
    assert world.sandbox.closed == world.sandbox.sessions         # and the sandbox too


def test_the_same_commit_with_the_same_tests_is_not_graded_twice(world):
    assignment = world.configure()
    world.code_host.push("room-lab-ana")
    world.services.grade_submission.execute(assignment, "ana")
    again = world.services.grade_submission.execute(assignment, "ana")
    assert again["status"] == "already graded"
    assert again["release"] == world.code_host.published[0]["url"]
    assert len(world.code_host.published) == 1

    forced = world.services.grade_submission.execute(assignment, "ana", force=True)
    assert forced["status"] == "graded" and len(world.code_host.published) == 2


def test_changing_the_tests_grades_again(world):
    assignment = world.configure()
    world.code_host.push("room-lab-ana")
    world.services.grade_submission.execute(assignment, "ana")
    world.workspace.fingerprint = "new-visible-tests"
    assert world.services.grade_submission.execute(assignment, "ana")["status"] == "graded"


def test_hidden_tests_run_but_are_not_shown(world):
    assignment = world.configure(hidden_tests=HIDDEN)
    world.code_host.push("room-lab-ana")
    world.plugin.failing = {"hidden 1"}
    world.plugin.outputs = {"hidden 1": "SECRET-OUTPUT"}
    summary = world.services.grade_submission.execute(assignment, "ana")

    assert [[t.name for t in group] for group in world.plugin.ran] == [
        ["visible 1", "visible 2"], ["hidden 1"]]
    # Each group in a sandbox of its own (V5).
    assert len(world.sandbox.sessions) == 2 and world.sandbox.closed == world.sandbox.sessions
    assert summary["max_points"] == 4
    body = world.code_host.published[0]["body"]
    assert f"hidden 1</b>: {HIDDEN_DETAIL}" in body
    for secret in ("SECRET-INPUT", "SECRET-EXPECTED", "SECRET-OUTPUT"):
        assert secret not in body
    [score] = world.pending.list_all()
    assert score.record["tests"][-1]["detail"] == "hidden"      # the platform is told it is


def test_hidden_tests_cannot_reuse_a_visible_name(world):
    assignment = world.configure(hidden_tests=[{**HIDDEN[0], "name": "visible 1"}])
    world.code_host.push("room-lab-ana")
    with pytest.raises(GradingError):
        world.services.grade_submission.execute(assignment, "ana")
    assert world.workspace.removed == world.workspace.prepared


def test_group_assignments_are_not_graded(world):
    world.platform.declare(declared("team", mode="group"))
    assignment = world.configure("team")
    world.code_host.push("room-team-ana")
    with pytest.raises(GradingError) as error:
        world.services.grade_submission.execute(assignment, "ana")
    assert error.value.code == "grading_error"
    assert world.code_host.published == []


def test_without_release_or_score(world):
    assignment = world.configure(publish_release=False, save_score=False)
    world.code_host.push("room-lab-ana")
    summary = world.services.grade_submission.execute(assignment, "ana")
    assert summary["status"] == "graded" and "release" not in summary and "score" not in summary
    assert world.code_host.published == [] and world.pending.count() == 0


def test_lateness_comes_from_the_due_date(world):
    world.platform.declare(declared("lab", due="2026-11-01T00:00:00Z"))
    assignment = world.configure()
    world.code_host.push("room-lab-ana", date="2026-11-03T18:00:00Z")
    assert world.services.grade_submission.execute(assignment, "ana")["late"] is True
    [score] = world.pending.list_all()
    assert score.record["late"] is True


def test_protected_files_restored_are_reported(world):
    world.workspace.restored = ["data/numbers.txt"]
    assignment = world.configure()
    world.code_host.push("room-lab-ana")
    world.services.grade_submission.execute(assignment, "ana")
    assert "`data/numbers.txt`" in world.code_host.published[0]["body"]


def test_dry_grading_publishes_nothing(world):
    assignment = world.configure()
    world.code_host.push("room-lab-ana")
    world.plugin.visible = [spec("only", points=3)]
    summary = world.services.grade_submission.execute(assignment, "ana", publish_result=False)
    assert summary["points"] == 3
    assert world.code_host.published == [] and world.pending.count() == 0


def test_already_graded_comes_from_the_graders_own_record(world):
    assignment = world.configure(publish_release=False)          # no Release to look at
    world.code_host.push("room-lab-ana")
    world.services.grade_submission.execute(assignment, "ana")
    again = world.services.grade_submission.execute(assignment, "ana")
    assert again["status"] == "already graded" and again["points"] == 2
    assert again["release"] is None
    [record] = world.graded.items.values()
    assert (record.repo, record.username, record.points) == ("org/room-lab-ana", "ana", 2)
