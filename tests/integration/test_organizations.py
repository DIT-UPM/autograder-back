# SPDX-License-Identifier: AGPL-3.0-or-later
"""Two organizations (two subjects) in one deployment, each with its own token, through the real
adapters, PostgreSQL and a fake GitHub that only answers each organization with its own token.

Both have a classroom `grupo-test`, an assignment `lab-2` and a student `ana`: their data must not
mix."""
import json
import logging
from dataclasses import replace

import pytest

from autograder.application.errors import AssignmentNotGradable, ScoresNotSaved
from autograder.bootstrap import build_container
from autograder.infrastructure.postgres.migrations import migrate
from conftest import ORG, SOLUTION, template_files

OTHER = "subject-b"
TOKENS = {ORG: "token-of-a", OTHER: "token-of-b"}


@pytest.fixture
def two(fake_github, settings):
    """The fake GitHub with a second organization, and a deployment serving both."""
    fake_github.token = TOKENS[ORG]
    b = fake_github.add_org(OTHER, TOKENS[OTHER])
    template = template_files()
    b.commit("prog-lab-2", template, "2026-11-01T10:00:00Z")
    b.put_file("classroom50", "grupo-test/assignments.json", json.dumps({
        "schema": "classroom50/assignments/v1",
        "assignments": [{"slug": "lab-2", "name": "Lab 2", "mode": "individual",
                         "template": {"owner": OTHER, "repo": "prog-lab-2", "branch": "main"},
                         "no_autograder": True, "grading": {"mode": "manual", "max_points": 7},
                         "due": "2026-11-05T22:00:00Z"}]}))
    b.put_file("classroom50", "grupo-test/scores.json", json.dumps(
        {"schema": "classroom50/scores/v1", "assignments": {}}))
    # In B, ana solved only the first exercise (in A, everything).
    b.commit("grupo-test-lab-2-ana", {**template, "exercise_01_greeting.py":
                                      (SOLUTION / "exercise_01_greeting.py").read_bytes()},
             "2026-11-03T18:00:00Z")
    container = build_container(replace(settings, organizations=dict(TOKENS)))
    migrate(container.pool)
    for org in TOKENS:
        container.services.sync_assignments.execute(org)
    yield fake_github, b, container
    container.close()


def test_both_organizations_are_graded_apart_each_with_its_own_token(two):
    a, b, ctx = two
    a.tokens_used.clear()
    for org in TOKENS:
        assignment = ctx.assignments.get(org, "grupo-test", "lab-2")
        ctx.services.grade_submission.execute(assignment, "ana")
    ctx.services.save_scores.execute()

    # Every request to an organization carried that organization's token, never the other's.
    assert {(org, token) for org, token in a.tokens_used} == set(TOKENS.items())
    score = {}
    for org, gh in ((ORG, a), (OTHER, b)):
        [rel] = gh.releases["grupo-test-lab-2-ana"]
        assert rel["html_url"].startswith(f"https://github.com/{org}/")
        data = json.loads(gh.read("classroom50", "grupo-test/scores.json"))
        [entry] = data["assignments"]["lab-2"]["entries"]
        score[org] = entry["submissions"][0]["score"]
    assert score == {ORG: 7, OTHER: 2}
    jobs = ctx.services.query_jobs.find(organization=OTHER)
    assert jobs == []                                       # graded directly, not queued
    assert len(ctx.assignments.list_all(OTHER)) == 1


def test_an_organization_whose_token_fails_does_not_stop_the_other(two, caplog):
    a, b, ctx = two
    for org in TOKENS:
        ctx.services.grade_submission.execute(ctx.assignments.get(org, "grupo-test", "lab-2"),
                                              "ana")
    a.token = "rotated"                         # A's token no longer works
    caplog.set_level(logging.DEBUG)
    with pytest.raises(ScoresNotSaved) as error:
        ctx.services.save_scores.execute()
    assert f"{ORG}/grupo-test" in error.value.message
    assert [p.organization for p in ctx.services.save_scores.list_pending()] == [ORG]
    assert "lab-2" in json.loads(b.read("classroom50", "grupo-test/scores.json"))["assignments"]

    states = {s.name: s for s in ctx.services.organizations.execute(refresh=True)}
    assert states[ORG].ok is False and states[OTHER].ok is True
    health = ctx.services.health.execute()
    assert (health.organizations, health.organizations_failing) == (2, 1)

    # A job of A fails; one of B is graded.
    for org in TOKENS:
        ctx.services.request_grading.execute(org, "grupo-test", "lab-2", ["ana"], force=True)
    while ctx.services.process_next_job.execute():
        pass
    jobs = {j.organization: j for j in ctx.services.query_jobs.find()}
    assert jobs[ORG].status == "error" and jobs[OTHER].status == "done"

    # No token anywhere: not in errors, job errors, logs or the settings' repr.
    seen = [error.value.message, jobs[ORG].error or "", caplog.text,
            repr(ctx.settings), repr(ctx.organizations.platform(ORG))]
    for token in (*TOKENS.values(), "rotated"):
        assert not [s for s in seen if token in s]


def test_a_template_another_organization_cannot_read_is_refused(two):
    _a, _b, ctx = two
    with pytest.raises(AssignmentNotGradable, match="could not be loaded"):
        ctx.services.assignments.put(OTHER, "grupo-test", "lab-2", f"{ORG}/prog-lab-2")
