# SPDX-License-Identifier: AGPL-3.0-or-later
"""Queueing a grading job. At most one queued job per student and assignment."""
from __future__ import annotations

from collections.abc import Callable

from ...domain.assignment import Assignment
from ..ports import JobStore


class EnqueueJob:
    def __init__(self, jobs: JobStore) -> None:
        self.jobs = jobs
        self._listeners: list[Callable[[], None]] = []

    def on_enqueued(self, listener: Callable[[], None]) -> None:
        """Called after a job is queued (the workers use it to start at once)."""
        self._listeners.append(listener)

    def execute(self, assignment: Assignment, user: str, force: bool = False,
                until: str | None = None, source: str = "api") -> str | None:
        """The job id, or None if the student already had a job waiting."""
        ident = self.jobs.enqueue(assignment.organization, assignment.classroom, assignment.slug,
                                  user, force, until, source)
        if ident:
            for listener in self._listeners:
                listener()
        return ident
