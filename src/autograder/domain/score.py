# SPDX-License-Identifier: AGPL-3.0-or-later
"""Scores graded but not yet written to the classroom platform."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from .grading import TestOutcome

SaveStatus = Literal["new", "updated", "kept"]


@dataclass(frozen=True)
class PendingScore:
    id: int
    organization: str
    classroom: str
    slug: str
    owner: str
    assignment_type: str
    record: dict[str, Any]      # the platform's result record
    force: bool = False
    created_at: datetime | None = None


@dataclass(frozen=True)
class GradedCommit:
    """A commit graded with a given set of tests. The grader's own record: what decides whether a
    commit was already graded, never anything in the student's repository."""
    repo: str                   # owner/name
    sha: str
    fingerprint: str            # of the visible and hidden tests
    classroom: str
    slug: str
    username: str
    points: int
    max_points: int
    release_url: str | None = None
    graded_at: datetime | None = None


@dataclass(frozen=True)
class GradingReport:
    """Everything the platform needs to build its result record for one grading run."""
    classroom: str
    assignment: str
    assignment_type: str
    owner: str
    commit_url: str
    review_url: str
    release_url: str
    date: str
    graded_at: str
    points: int
    max_points: int
    tests: tuple[TestOutcome, ...]
    hidden: frozenset[str]          # names of the hidden tests
