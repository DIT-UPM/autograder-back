# SPDX-License-Identifier: AGPL-3.0-or-later
"""Request and response models of the API (DTOs). Their descriptions and examples are what the API
docs (/docs) show for each endpoint."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

SLUG_PATTERN = r"^[a-z0-9][a-z0-9-]{1,99}$"


# ─── Errors ──────────────────────────────────────────────────────────────────

class ErrorOut(BaseModel):
    """Every error response. Translate by `code`; `message` is the English fallback."""
    code: str = Field(description="Machine-readable error code.",
                      examples=["assignment_not_configured"])
    message: str = Field(description="What went wrong, in English.")
    params: dict[str, Any] = Field(default_factory=dict,
                                   description="Values the message refers to.")


# ─── Access and organizations ────────────────────────────────────────────────

class LoginIn(BaseModel):
    secret: str = Field(description="The deployment's administrator secret (GRADER_API_TOKEN).",
                        min_length=1, max_length=1024)


class SessionOut(BaseModel):
    expires_at: datetime = Field(description="When the session ends: log in again then.")


class OrganizationOut(BaseModel):
    name: str = Field(description="GitHub organization (one per subject).",
                      examples=["my-subject-2026"])
    reachable: bool | None = Field(description="Whether its token can read its Classroom 50 "
                                               "configuration (null: not checked yet).")
    error: str = Field("", description="Why it cannot be reached.")


class AuditEntryOut(BaseModel):
    at: datetime
    action: Literal["hidden_tests_set", "hidden_tests_removed", "assignment_removed",
                    "grading_forced"]
    organization: str
    classroom: str
    assignment: str
    details: dict[str, Any] = Field(
        default_factory=dict, description="What changed: counts, names and options. Never a "
                                          "hidden test's input or expected output.")


# ─── Assignments ─────────────────────────────────────────────────────────────

class AssignmentIn(BaseModel):
    template: str = Field(
        description="Assignment repository, as `organization/repository`. The grader reads the "
                    "visible tests from its `.grader/` folder.",
        pattern=r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", examples=["my-org/my-assignment"])
    ref: str = Field("main", description="Branch, tag or commit of the template to read the "
                                         "tests from.")
    publish_release: bool = Field(True, description="Publish a Release with the result in the "
                                                    "student's repository.")
    save_score: bool = Field(True, description="Write the score to Classroom 50.")


class WatchIn(BaseModel):
    enabled: bool = Field(False, description="Grade every push automatically. Off by default: "
                                             "submissions are only graded when asked through "
                                             "`POST .../grade`.")
    interval_seconds: int = Field(120, ge=30, le=86400,
                                  description="How often to check for new pushes.")


class WatchOut(BaseModel):
    enabled: bool
    interval_seconds: int
    last_round_at: datetime | None = Field(None, description="When pushes were last checked.")


class AssignmentOut(BaseModel):
    organization: str = Field(examples=["my-subject-2026"])
    classroom: str = Field(examples=["grupo-test"])
    assignment: str = Field(examples=["example"])
    template: str
    ref: str
    publish_release: bool
    save_score: bool
    hidden_tests: int = Field(description="Number of hidden tests.")
    watch: WatchOut
    created_at: datetime
    updated_at: datetime
    warnings: list[str] = Field(default_factory=list,
                                description="Problems found when saving the assignment.")


class HiddenTestsIn(BaseModel):
    tests: list[dict[str, Any]] = Field(
        description="Tests only the grader runs, in the Classroom 50 format (the same as "
                    "`.grader/tests.json`). They are added to the visible ones and run in a "
                    "sandbox of their own. Types: `io`, `run` and `function` (calls a function "
                    "of the student with `args` and compares the value returned with "
                    "`expected`, within `tolerance`); not `python`, because student code runs "
                    "inside pytest and can change its result. `input` and `expected` go inline: "
                    "`input-file` and `expected-file` are not supported. Students see in their "
                    "Release whether each hidden test passed, but not its input, expected "
                    "output or their own output.",
        examples=[[{"name": "Exercise 1 · hidden case 1",
                    "type": "io", "run": "python exercise_01_greeting.py",
                    "input": "Marta\n", "expected": "Hello, Marta.",
                    "comparison": "included", "timeout": 10, "points": 1},
                   {"name": "Exercise 3 · hidden case 1", "type": "function",
                    "run": "exercise_03_temperature.py", "function": "celsius_to_fahrenheit",
                    "args": [37.5], "expected": 99.5, "tolerance": 1e-9, "points": 1}]])


class HiddenTestsOut(BaseModel):
    tests: list[dict[str, Any]]
    points: int = Field(description="Total points of the hidden tests.")


class SyncRequest(BaseModel):
    classroom: str | None = Field(None, description="Only this classroom. Leave it out to "
                                                       "sync every classroom.",
                                     examples=["grupo-test"])
    remove_missing: bool = Field(False, description="Remove the assignments that Classroom 50 no "
                                                    "longer has or that are no longer gradable. "
                                                    "Their hidden tests are removed with them.")
    dry_run: bool = Field(False, description="Only report what would change.")


class SyncItemOut(BaseModel):
    classroom: str
    assignment: str
    action: Literal["added", "updated", "unchanged", "skipped", "missing", "removed"] = Field(
        description="`skipped`: declared in Classroom 50 but not gradable here (`reason` says "
                    "why). `missing`: configured here but not gradable in Classroom 50 any more; "
                    "kept unless `remove_missing`.")
    reason: str = ""
    template: str | None = None
    warnings: list[str] = Field(default_factory=list)


class StudentOut(BaseModel):
    user: str = Field(description="GitHub username.", examples=["ana"])
    repo: str = Field(examples=["grupo-test-example-ana"])
    pushed_at: str | None = Field(None, description="Last push to the repository.")


# ─── Grading ─────────────────────────────────────────────────────────────────

class GradeRequest(BaseModel):
    students: list[str] | None = Field(
        None, description="GitHub usernames. Leave it out to grade every student who accepted "
                          "the assignment.", examples=[["ana", "luis"]])
    until: datetime | None = Field(
        None, description="Grade the latest commit before this date (what was submitted on "
                          "time), instead of the latest one.", examples=["2026-11-15T22:59:00Z"])
    force: bool = Field(False, description="Grade even if that commit was already graded with "
                                           "the same tests, and overwrite scores a teacher "
                                           "entered by hand on the Classroom 50 web.")


class GradeResponse(BaseModel):
    jobs: list[str] = Field(description="Ids of the queued jobs.")
    students: int = Field(description="Students the request covered.")
    already_queued: list[str] = Field(
        description="Students who already had a job waiting: it was not queued twice.")


# ─── Jobs ────────────────────────────────────────────────────────────────────

class TestOut(BaseModel):
    name: str
    passed: bool
    points: int
    max_points: int
    reason: str = ""


class JobOut(BaseModel):
    id: str
    organization: str
    classroom: str
    assignment: str
    user: str
    source: Literal["api", "watch"] = Field(description="Who asked for it: the API or the push "
                                                        "watcher.")
    status: Literal["queued", "grading", "done", "error"]
    force: bool
    until: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    outcome: str | None = Field(None, description="`graded`, or `already graded` if that "
                                                     "commit had been graded with the same tests.")
    commit: str | None = None
    points: int | None = None
    max_points: int | None = None
    late: bool | None = None
    release_url: str | None = None
    tests: list[TestOut] | None = None
    error: str | None = None


# ─── Scores ──────────────────────────────────────────────────────────────────

class PendingScoreOut(BaseModel):
    organization: str
    classroom: str
    assignment: str
    user: str
    score: int
    max_score: int
    graded_at: str
    queued_at: datetime


class SavedScoreOut(BaseModel):
    organization: str
    classroom: str
    assignment: str
    user: str
    result: Literal["new", "updated", "kept"] = Field(
        description="`kept`: the student has a score a teacher entered by hand on the web, and "
                    "it was not overwritten.")


# ─── Health ──────────────────────────────────────────────────────────────────

class HealthOut(BaseModel):
    status: Literal["ok", "degraded"]
    database: bool
    sandbox_image: bool | None = Field(None, description="Whether the sandbox image exists "
                                                            "(null: Docker not reachable).")
    organizations: int = Field(description="Organizations this deployment serves.")
    organizations_failing: int = Field(description="Organizations whose token does not work, "
                                                   "as last checked (`GET /organizations` "
                                                   "says which).")
    queued: int
    grading: int
    pending_scores: int
    watched_assignments: int
