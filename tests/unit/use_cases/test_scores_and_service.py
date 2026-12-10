# SPDX-License-Identifier: AGPL-3.0-or-later
"""Saving scores, health and recovering after a stop."""
import pytest

from autograder.application.errors import ScoresNotSaved


def add(world, classroom, user, force=False):
    world.pending.add("org", classroom, "lab", "individual",
                      {"owner": user, "score": 1, "max-score": 2, "graded_at": "x"}, force)


def test_scores_are_saved_one_write_per_classroom(world):
    add(world, "room", "ana")
    add(world, "room", "luis")
    add(world, "other", "eva")
    world.platform.kept = {"luis"}
    statuses = world.services.save_scores.execute()
    assert statuses == {("org", "room", "lab", "ana"): "new",
                        ("org", "room", "lab", "luis"): "kept",
                        ("org", "other", "lab", "eva"): "new"}
    assert sorted(c for c, _ in world.platform.saved) == ["other", "room"]
    assert world.services.save_scores.pending_count() == 0


def test_scores_that_fail_stay_pending(world):
    add(world, "room", "ana")
    add(world, "other", "eva")
    world.platform.failing = {"room"}
    with pytest.raises(ScoresNotSaved) as error:
        world.services.save_scores.execute()
    assert error.value.message.startswith(
        "some scores could not be written and stay pending: org/room")
    assert [s.owner for s in world.services.save_scores.list_pending()] == ["ana"]


def test_health(world):
    world.configure(watch_enabled=True)
    health = world.services.health.execute()
    assert (health.status, health.database, health.watched_assignments) == ("ok", True, 1)
    world.sandbox.is_ready = None
    assert world.services.health.execute().status == "degraded"
    world.assignments.available = False
    down = world.services.health.execute()
    assert (down.database, down.queued, down.watched_assignments) == (False, 0, 0)


def test_recover_after_a_stop(world):
    assignment = world.configure()
    world.services.enqueue_job.execute(assignment, "ana")
    world.jobs.claim()
    world.sandbox.leftovers = 2
    world.services.recover.execute()
    assert world.jobs.counts() == {"queued": 1, "grading": 0}
    assert world.sandbox.leftovers == 0
