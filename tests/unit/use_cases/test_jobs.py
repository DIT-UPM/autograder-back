# SPDX-License-Identifier: AGPL-3.0-or-later
"""Queueing, requesting, running and reading jobs; push watching."""
import pytest

from autograder.application.errors import AssignmentNotConfigured, JobNotFound
from autograder.domain.submission import StudentRepository


def students(world, *names, pushed="2026-11-01T00:00:00Z"):
    world.platform.students[("room", "lab")] = [
        StudentRepository(user=n, repo=f"room-lab-{n}", pushed_at=pushed) for n in names]
    for n in names:
        world.code_host.push(f"room-lab-{n}")


def test_enqueue_tells_the_workers(world):
    assignment = world.configure()
    woken = []
    world.services.enqueue_job.on_enqueued(lambda: woken.append(1))
    assert world.services.enqueue_job.execute(assignment, "ana")
    assert world.services.enqueue_job.execute(assignment, "ANA") is None   # already waiting
    assert woken == [1]


def test_request_grading(world):
    world.configure()
    students(world, "ana", "luis")
    request = world.services.request_grading
    first = request.execute("org", "room", "lab")
    assert (len(first.jobs), first.students, first.already_queued) == (2, 2, [])
    again = request.execute("org", "room", "lab", ["ana", "eva"], until="2026-11-05T00:00:00Z")
    assert again.already_queued == ["ana"] and len(again.jobs) == 1
    assert world.jobs.get(again.jobs[0]).until == "2026-11-05T00:00:00Z"
    with pytest.raises(AssignmentNotConfigured):
        request.execute("org", "room", "nope")


def test_process_next_job(world):
    assignment = world.configure()
    students(world, "ana")
    run = world.services.process_next_job
    assert run.execute() is False                                 # empty queue
    ident = world.services.enqueue_job.execute(assignment, "ana")
    failing = world.services.enqueue_job.execute(assignment, "nobody")   # no repository
    assert run.execute() and run.execute()
    assert world.jobs.get(ident).status == "done" and world.jobs.get(ident).points == 2
    assert world.jobs.get(failing).status == "error"
    assert "room-lab-nobody not found" in world.jobs.get(failing).error


def test_a_job_whose_assignment_was_removed_fails(world):
    assignment = world.configure()
    ident = world.services.enqueue_job.execute(assignment, "ana")
    world.assignments.delete("org", "room", "lab")
    world.services.process_next_job.execute()
    assert world.jobs.get(ident).error == "assignment org/room/lab no longer exists"


def test_query_jobs(world):
    assignment = world.configure()
    ident = world.services.enqueue_job.execute(assignment, "ana")
    assert [j.id for j in world.services.query_jobs.find(username="ANA")] == [ident]
    assert world.services.query_jobs.find(status="done") == []
    with pytest.raises(JobNotFound):
        world.services.query_jobs.get("nope")


def test_watch_queues_only_new_pushes(world):
    world.configure(watch_enabled=True, watch_interval=60)
    students(world, "ana", "luis")
    watch = world.services.watch_pushes
    watch.run_due()
    assert world.jobs.counts()["queued"] == 2
    world.jobs.items.clear()
    watch.run_due()                                     # the interval has not passed
    world.clock.advance(60)
    watch.run_due()                                     # nobody pushed again
    assert world.jobs.counts()["queued"] == 0
    world.platform.students[("room", "lab")][0] = StudentRepository(
        "ana", "room-lab-ana", "2026-11-02T00:00:00Z")
    assert watch.run_now("org", "room", "lab") == 1


def test_watch_settings(world):
    world.configure()
    updated = world.services.watch_pushes.set_watch("org", "room", "lab", True, 30)
    assert updated.watch_enabled and updated.watch_interval == 30
    with pytest.raises(AssignmentNotConfigured):
        world.services.watch_pushes.set_watch("org", "room", "nope", True, 30)


def test_a_watch_failure_waits_for_the_next_round(world, monkeypatch):
    world.configure(watch_enabled=True)

    def broken(assignment):
        raise RuntimeError("platform down")
    monkeypatch.setattr(world.platform, "student_repositories", broken)
    world.services.watch_pushes.run_due()
    assert world.assignments.get("org", "room", "lab").last_watch_at == world.clock.now()
    assert world.assignments.due_for_watch() == []


def test_list_students(world):
    world.configure()
    students(world, "ana")
    assert [s.user for s in world.services.list_students.execute("org", "room", "lab")] == ["ana"]
    with pytest.raises(AssignmentNotConfigured):
        world.services.list_students.execute("org", "room", "nope")
