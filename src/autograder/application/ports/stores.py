# SPDX-License-Identifier: AGPL-3.0-or-later
"""Persistence, one store per aggregate. The database is the state of record."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from ...domain.assignment import Assignment
from ...domain.job import Job
from ...domain.score import GradedCommit, PendingScore


class Store(ABC):
    @abstractmethod
    def ping(self) -> bool:
        """Whether the storage can be reached."""


class AssignmentStore(Store):
    @abstractmethod
    def list_all(self) -> list[Assignment]: ...

    @abstractmethod
    def get(self, classroom: str, slug: str) -> Assignment | None: ...

    @abstractmethod
    def upsert(self, classroom: str, slug: str, template: str, ref: str, publish_release: bool,
               save_score: bool) -> Assignment:
        """Adds or updates an assignment, keeping its hidden tests and watch settings."""

    @abstractmethod
    def delete(self, classroom: str, slug: str) -> bool: ...

    @abstractmethod
    def set_watch(self, classroom: str, slug: str, enabled: bool,
                  interval: int) -> Assignment | None: ...

    @abstractmethod
    def set_hidden_tests(self, classroom: str, slug: str,
                         tests: list[dict[str, Any]] | None) -> Assignment | None: ...

    @abstractmethod
    def due_for_watch(self) -> list[Assignment]:
        """Watched assignments whose interval has passed since their last round."""

    @abstractmethod
    def mark_watched(self, classroom: str, slug: str) -> None: ...

    @abstractmethod
    def watch_state(self, classroom: str, slug: str) -> dict[str, str]:
        """{repository: last push seen}."""

    @abstractmethod
    def set_pushed(self, classroom: str, slug: str, repo: str, pushed_at: str) -> None: ...


class JobStore(Store):
    @abstractmethod
    def enqueue(self, classroom: str, slug: str, username: str, force: bool = False,
                until: str | None = None, source: str = "api") -> str | None:
        """Queues a job. Returns its id, or None if that student already has one queued."""

    @abstractmethod
    def claim(self) -> Job | None:
        """Takes the oldest queued job and marks it as being graded."""

    @abstractmethod
    def finish(self, ident: str, summary: dict[str, Any]) -> None: ...

    @abstractmethod
    def fail(self, ident: str, error: str) -> None: ...

    @abstractmethod
    def requeue_interrupted(self) -> int:
        """Jobs left half-way by a stop go back to the queue. Returns how many."""

    @abstractmethod
    def get(self, ident: str) -> Job | None: ...

    @abstractmethod
    def find(self, classroom: str | None = None, slug: str | None = None,
             username: str | None = None, status: str | None = None,
             limit: int = 100) -> list[Job]: ...

    @abstractmethod
    def counts(self) -> dict[str, int]:
        """{"queued": n, "grading": n}."""


class PendingScoreStore(Store):
    @abstractmethod
    def add(self, classroom: str, slug: str, assignment_type: str, record: dict[str, Any],
            force: bool = False) -> None:
        """A newer score for the same student replaces the pending one."""

    @abstractmethod
    def list_all(self) -> list[PendingScore]: ...

    @abstractmethod
    def delete(self, ids: list[int]) -> None:
        """Deletes exactly these rows; a score replaced meanwhile has a new id and stays."""

    @abstractmethod
    def count(self) -> int: ...


class GradedCommitStore(Store):
    @abstractmethod
    def find(self, repo: str, sha: str, fingerprint: str) -> GradedCommit | None:
        """The last grading of this commit with these tests, if any."""

    @abstractmethod
    def add(self, graded: GradedCommit) -> None:
        """Records a grading; a later one of the same commit and tests replaces it."""
