# SPDX-License-Identifier: AGPL-3.0-or-later
"""Assignments: the ones this service grades, and the ones a classroom platform declares."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass
class Assignment:
    """An assignment graded by this service."""
    organization: str                              # the GitHub organization of the subject
    classroom: str
    slug: str
    template: str                                  # "owner/repo": the tests come from here
    ref: str = "main"
    grader_dir: str = ".grader"
    publish_release: bool = True                   # publish the result to the student
    save_score: bool = True                        # write the score to the classroom platform
    hidden_tests: list[dict[str, Any]] | None = None   # tests students do not see
    watch_enabled: bool = False
    watch_interval: int = 120
    last_watch_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    @property
    def key(self) -> str:
        return f"{self.organization}/{self.classroom}/{self.slug}"


@dataclass(frozen=True)
class TemplateRef:
    repo: str          # "owner/repo"
    branch: str


@dataclass(frozen=True)
class DeclaredAssignment:
    """An assignment as the classroom platform declares it."""
    classroom: str
    slug: str
    mode: str = "individual"
    template: TemplateRef | None = None
    uses_platform_autograder: bool = True   # pushes spend CI minutes on the platform's grader
    grading_mode: str | None = None
    max_points: int | None = None
    due: str | None = None                   # ISO 8601

    @property
    def individual(self) -> bool:
        return self.mode == "individual"
