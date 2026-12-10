# SPDX-License-Identifier: AGPL-3.0-or-later
"""What gets graded: a student's repository at a commit, and the assignment template."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class StudentRepository:
    user: str
    repo: str
    pushed_at: str     # "" if unknown


@dataclass(frozen=True)
class Commit:
    """A commit of a repository, as the code host reports it."""
    owner: str
    repo: str
    sha: str
    date: str          # UTC, "YYYY-MM-DDTHH:MM:SSZ"
    branch: str
    url: str           # web page of the commit
    review_url: str    # web page with everything the student changed
    date_source: str = "push"   # "push": the code host's push time; "commit": the commit's own


@dataclass(frozen=True)
class Submission:
    classroom: str
    assignment: str
    user: str
    commit: Commit

    @property
    def repo(self) -> str:
        return self.commit.repo

    @property
    def sha(self) -> str:
        return self.commit.sha

    @property
    def sha7(self) -> str:
        return self.commit.sha[:7]

    @property
    def date(self) -> str:
        return self.commit.date


@dataclass
class Template:
    """An assignment template extracted at a commit."""
    repo: str                       # "owner/repo"
    sha: str
    dir: Path                       # where it is extracted
    settings: dict[str, Any] = field(default_factory=dict)  # [assignment] of assignment.toml

    @property
    def sha7(self) -> str:
        return self.sha[:7]


@dataclass(frozen=True)
class PreparedSubmission:
    """The student's code with the template's grader folder and protected files put back."""
    folder: Path
    restored: list[str]             # protected files taken from the template
