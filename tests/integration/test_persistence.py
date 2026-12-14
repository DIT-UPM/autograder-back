# SPDX-License-Identifier: AGPL-3.0-or-later
"""What the database adds: hidden tests, and resuming where the service stopped."""
import json

from autograder.bootstrap import build_container
from conftest import ORG

HIDDEN = [
    {"name": "Hidden case 1", "type": "io",
     "run": "python exercise_01_greeting.py", "input": "Marta\n",
     "expected": "Hello, Marta. Welcome to the course.", "comparison": "included", "points": 1},
    {"name": "Hidden case 2", "type": "io",
     "run": "python exercise_01_greeting.py", "input": "HIDDEN-INPUT-2\n",
     "expected": "SECRET-EXPECTED-TEXT", "comparison": "included", "points": 2},
]


def test_hidden_tests_count_but_are_not_shown(env):
    gh, ctx, assignment = env
    assignment = ctx.assignments.set_hidden_tests(ORG, "grupo-test", "lab-2", HIDDEN)
    r = ctx.services.grade_submission.execute(assignment, "ana")
    names = [t["name"] for t in r["tests"]]
    assert names[-2:] == [t["name"] for t in HIDDEN] and r["max_points"] == 12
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
    assignment = ctx.assignments.set_hidden_tests(ORG, "grupo-test", "lab-2", HIDDEN[:1])
    assert ctx.services.grade_submission.execute(assignment, "ana")["status"] == "graded"


def test_pending_scores_survive_a_restart(env, settings):
    _gh, ctx, assignment = env
    ctx.services.grade_submission.execute(assignment, "ana")
    ctx.close()                                   # the service stops before saving
    restarted = build_container(settings)         # ...and starts again
    assert restarted.services.save_scores.pending_count() == 1
    assert restarted.services.save_scores.execute() == {(ORG, "grupo-test", "lab-2", "ana"): "new"}
    assert restarted.services.save_scores.pending_count() == 0
    restarted.close()


def test_interrupted_jobs_are_queued_again(env, settings):
    _gh, ctx, _assignment = env
    ident = ctx.jobs.enqueue(ORG, "grupo-test", "lab-2", "ana")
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


def test_a_database_of_the_previous_version_is_upgraded(database_url):
    """Version 2 had no organizations: its tables are recreated, graded commits are kept."""
    import psycopg

    from autograder.infrastructure.postgres.connection import create_pool
    from autograder.infrastructure.postgres.migrations import MIGRATIONS, migrate

    with psycopg.connect(database_url, autocommit=True) as conn:
        conn.execute("CREATE TABLE schema_version (version integer NOT NULL)")
        conn.execute("INSERT INTO schema_version VALUES (2)")
        for sql in MIGRATIONS[:2]:
            conn.execute(sql)
        conn.execute("INSERT INTO assignments (classroom, slug, template) VALUES ('c', 's', 'o/t')")
        conn.execute("INSERT INTO graded_commits VALUES ('o/r', 'sha', 'fp', 'c', 's', 'u', 1, 2)")
    pool = create_pool(database_url)
    try:
        assert migrate(pool) == len(MIGRATIONS) == 3
        with pool.connection() as conn:
            assert conn.execute("SELECT count(*) AS n FROM assignments").fetchone()["n"] == 0
            assert conn.execute("SELECT count(*) AS n FROM graded_commits").fetchone()["n"] == 1
            columns = {r["column_name"] for r in conn.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_name = 'jobs'").fetchall()}
            assert "organization" in columns
    finally:
        pool.close()
