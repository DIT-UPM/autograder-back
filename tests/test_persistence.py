# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the database adds: hidden tests, and resuming where the service stopped."""
import json

from autograder.bootstrap import build_container

HIDDEN = [
    {"name": "Hidden case 1", "type": "io",
     "run": "python exercise_01_greeting.py", "input": "Marta\n",
     "expected": "Hola, Marta. Bienvenida a PROG.", "comparison": "included", "points": 1},
    {"name": "Hidden case 2", "type": "io",
     "run": "python exercise_01_greeting.py", "input": "HIDDEN-INPUT-2\n",
     "expected": "SECRET-EXPECTED-TEXT", "comparison": "included", "points": 2},
]


def test_hidden_tests_count_but_are_not_shown(env):
    gh, ctx, assignment = env
    assignment = ctx.assignments.set_hidden_tests("grupo-test", "lab-2", HIDDEN)
    r = ctx.services.grade_submission.execute(assignment, "ana")
    names = [t["name"] for t in r["tests"]]
    assert names[-2:] == [t["name"] for t in HIDDEN] and r["max_points"] == 10
    [release] = gh.releases["grupo-test-lab-2-ana"]
    assert "Hidden case 2" in release["body"]                    # students see it failed...
    assert "SECRET-EXPECTED-TEXT" not in release["body"]       # ...but not what was expected
    assert "HIDDEN-INPUT-2" not in release["body"]     # nor the input or their output
    result = json.loads(gh.assets[release["id"]]["result.json"])
    assert "SECRET" not in json.dumps(result)


def test_changing_hidden_tests_grades_again(env):
    _gh, ctx, assignment = env
    assert ctx.services.grade_submission.execute(assignment, "ana")["status"] == "graded"
    assert ctx.services.grade_submission.execute(assignment, "ana")["status"] == "already graded"
    assignment = ctx.assignments.set_hidden_tests("grupo-test", "lab-2", HIDDEN[:1])
    assert ctx.services.grade_submission.execute(assignment, "ana")["status"] == "graded"


def test_pending_scores_survive_a_restart(env, settings):
    _gh, ctx, assignment = env
    ctx.services.grade_submission.execute(assignment, "ana")
    ctx.close()                                   # the service stops before saving
    restarted = build_container(settings)         # ...and starts again
    assert restarted.services.save_scores.pending_count() == 1
    assert restarted.services.save_scores.execute() == {("grupo-test", "lab-2", "ana"): "new"}
    assert restarted.services.save_scores.pending_count() == 0
    restarted.close()


def test_interrupted_jobs_are_queued_again(env, settings):
    _gh, ctx, _assignment = env
    ident = ctx.jobs.enqueue("grupo-test", "lab-2", "ana")
    assert ctx.jobs.claim().id == ident           # a worker takes it...
    ctx.close()                                   # ...and the service dies half-way
    restarted = build_container(settings)
    assert restarted.jobs.requeue_interrupted() == 1
    assert restarted.jobs.get(ident).status == "queued"
    restarted.close()


def test_one_queued_job_per_student(env):
    _gh, ctx, assignment = env
    enqueue = ctx.services.enqueue_job
    assert enqueue.execute(assignment, "ana")
    assert enqueue.execute(assignment, "ANA") is None     # same student, already waiting
    assert enqueue.execute(assignment, "luis")
