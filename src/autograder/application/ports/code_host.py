# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ...domain.submission import Commit, Submission


@dataclass(frozen=True)
class PublishedResult:
    url: str
    handle: Any = None      # what the code host needs to attach files to it


class CodeHost(ABC):
    """Where the repositories live (GitHub). Failures raise `ExternalServiceError`."""

    @abstractmethod
    def latest_commit(self, repo: str, until: str | None = None) -> Commit:
        """The latest commit on the default branch of one of the organization's repositories,
        or the latest one before `until`."""

    @abstractmethod
    def resolve(self, repo: str, ref: str) -> str:
        """The commit sha a branch, tag or sha of `owner/repo` points to."""

    @abstractmethod
    def download(self, repo: str, sha: str, dest: Path) -> None:
        """Extracts `owner/repo` at `sha` into `dest`, safely (nothing outside `dest`)."""

    @abstractmethod
    def find_result(self, submission: Submission, fingerprint: str) -> str | None:
        """URL of a result already published for this commit with these tests, if any."""

    @abstractmethod
    def publish_result(self, submission: Submission, title: str, body: str, fingerprint: str,
                       stamp: str) -> PublishedResult:
        """Publishes a result for the student (a Release on the graded commit)."""

    @abstractmethod
    def attach(self, published: PublishedResult, name: str, data: bytes) -> None:
        """Attaches a file to a published result."""
