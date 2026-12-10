# SPDX-License-Identifier: AGPL-3.0-or-later
"""The full cycle against a fake GitHub: list submissions, grade, publish the Release and save the
score in scores.json as the Classroom 50 web would."""
import json
import os
from pathlib import Path

import pytest

from autograder.infrastructure.classroom50 import scores_file as publish
from conftest import ORG, SOLUTION, template_files

SCHEMAS = os.environ.get("CLASSROOM50_SCHEMAS")  # schemas/ folder of a classroom50 clone


def test_full_cycle(env):
    gh, ctx, assignment = env
    users = [s.user for s in ctx.services.list_students.execute(ORG, "grupo-test", "lab-2")]
    assert sorted(users) == ["ana", "luis"]             # pepe belongs to lab-2-b

    r_ana = ctx.services.grade_submission.execute(assignment, "ana")
    r_luis = ctx.services.grade_submission.execute(assignment, "luis")
    assert (r_ana["points"], r_ana["max_points"]) == (7, 7)
    assert r_luis["points"] == 0                         # his tweaked tests do not count
    assert r_ana["late"] is False

    # Release in the student's repository, on the graded commit, with result.json attached.
    [rel] = gh.releases["grupo-test-lab-2-ana"]
    assert rel["tag_name"].startswith("grading/") and rel["name"].startswith("Grading: 7/7")
    assert "All tests passed" in rel["body"]
    result = json.loads(gh.assets[rel["id"]]["result.json"])
    assert result["schema"] == "classroom50/result/v1" and result["owner"] == "ana"
    assert result["release"] == rel["html_url"]
    [rel_luis] = gh.releases["grupo-test-lab-2-luis"]
    assert "❌" in rel_luis["body"] and "What failed" in rel_luis["body"]

    # Scores are written together, in a single commit with [skip ci].
    assert gh.content_commits == []
    statuses = ctx.services.save_scores.execute()
    assert set(statuses.values()) == {"new"}
    assert len(gh.content_commits) == 1 and "[skip ci]" in gh.content_commits[0]
    scores = json.loads(gh.read("classroom50", "grupo-test/scores.json"))
    assert "factorial-test" in scores["assignments"]     # what was there is kept
    entries = {e["owner"]: e for e in scores["assignments"]["lab-2"]["entries"]}
    assert entries["ana"]["override"] is True
    record = entries["ana"]["submissions"][0]
    assert record["score"] == 7 and record["submission"].startswith("submit/manual-grader-")
    assert "assignment" not in record and record["late"] is False

    if SCHEMAS:
        jsonschema = pytest.importorskip("jsonschema")
        schemas = Path(SCHEMAS)
        jsonschema.validate(result, json.loads((schemas / "result-v1.schema.json").read_text()))
        jsonschema.validate(scores, json.loads((schemas / "scores-v1.schema.json").read_text()))


def test_does_not_repeat_what_is_already_graded(env):
    gh, ctx, assignment = env
    ctx.services.grade_submission.execute(assignment, "ana")
    ctx.services.save_scores.execute()
    second = ctx.services.grade_submission.execute(assignment, "ana")
    assert second["status"] == "already graded"
    assert len(gh.releases["grupo-test-lab-2-ana"]) == 1
    assert ctx.services.save_scores.pending_count() == 0


def test_keeps_the_teacher_manual_score(env):
    gh, ctx, assignment = env
    ctx.services.grade_submission.execute(assignment, "luis")
    ctx.services.save_scores.execute()
    # The teacher gives him a 5 by hand on the Classroom 50 web.
    scores = json.loads(gh.read("classroom50", "grupo-test/scores.json"))
    entry = scores["assignments"]["lab-2"]["entries"][0]
    entry["submissions"].insert(0, {**entry["submissions"][0], "score": 5,
                                    "submission": "submit/manual-2026-11-06T10-00-00Z"})
    gh.put_file("classroom50", "grupo-test/scores.json", json.dumps(scores))
    # Luis pushes another version, after the deadline.
    gh.commit("grupo-test-lab-2-luis",
              {**template_files(), "exercise_01_greeting.py":
               (SOLUTION / "exercise_01_greeting.py").read_bytes()}, "2026-11-07T09:00:00Z")
    r = ctx.services.grade_submission.execute(assignment, "luis")
    assert r["points"] == 2 and r["late"] is True
    assert ctx.services.save_scores.execute()[(ORG, "grupo-test", "lab-2", "luis")] == "kept"
    scores = json.loads(gh.read("classroom50", "grupo-test/scores.json"))
    assert scores["assignments"]["lab-2"]["entries"][0]["submissions"][0]["score"] == 5


def test_until_grades_what_was_submitted_on_time(env):
    gh, ctx, assignment = env
    gh.commit("grupo-test-lab-2-ana", template_files(), "2026-11-08T09:00:00Z")
    late = ctx.services.grade_submission.execute(assignment, "ana")
    on_time = ctx.services.grade_submission.execute(assignment, "ana", until="2026-11-05T22:00:00Z")
    assert (late["points"], on_time["points"]) == (0, 7)
    ctx.services.save_scores.execute()
    scores = json.loads(gh.read("classroom50", "grupo-test/scores.json"))
    [entry] = scores["assignments"]["lab-2"]["entries"]
    assert entry["submissions"][0]["score"] == 7         # the on-time one stays as the score


def test_conflict_on_write_retries(env, monkeypatch):
    gh, ctx, assignment = env
    ctx.services.grade_submission.execute(assignment, "ana")
    client = ctx.organizations.platform(ORG).gh    # the organization's GitHub client
    write = client.write_file
    calls = []

    def with_race(*a, **k):
        if not calls:   # right before our first commit, someone else writes scores.json
            calls.append(1)
            gh.put_file("classroom50", "grupo-test/scores.json",
                        gh.read("classroom50", "grupo-test/scores.json") + " ")
        return write(*a, **k)

    monkeypatch.setattr(client, "write_file", with_race)
    assert ctx.services.save_scores.execute()[(ORG, "grupo-test", "lab-2", "ana")] == "new"


def test_apply_score_over_autograded_submission():
    scores = {"schema": "classroom50/scores/v1", "assignments": {"t": {"type": "individual",
              "entries": [{"owner": "Ana", "submissions": [
                  {"submission": "submit/2026-01-01T00-00-00Z-abc",
                   "datetime": "2026-01-01T00:00:00Z", "score": 1}]}]}}}
    record = {"owner": "ana", "submission": publish.SUBMISSION_PREFIX + "x",
              "datetime": "2026-01-02T00:00:00Z", "score": 3, "assignment": "t"}
    assert publish.apply_score(scores, "t", "individual", record) == "updated"
    entry = scores["assignments"]["t"]["entries"][0]
    assert entry["override"] is True and [s["score"] for s in entry["submissions"]] == [3, 1]


def test_scores_from_earlier_versions_are_not_teacher_scores():
    scores = {"assignments": {"t": {"type": "individual", "entries": [{"owner": "ana",
                                                                        "submissions": [
        {"submission": "submit/manual-corrector-2026-01-01T00-00-00Z",
         "datetime": "2026-01-01T00:00:00Z", "score": 1}]}]}}}
    record = {"owner": "ana", "submission": publish.SUBMISSION_PREFIX + "x",
              "datetime": "2026-01-02T00:00:00Z", "score": 3}
    assert publish.apply_score(scores, "t", "individual", record) == "updated"
