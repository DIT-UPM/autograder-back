# SPDX-License-Identifier: AGPL-3.0-or-later
"""Whether the service can work: storage, sandbox, and how much work is waiting."""
from __future__ import annotations

from dataclasses import dataclass

from ..ports import AssignmentStore, JobStore, PendingScoreStore, Sandbox


@dataclass(frozen=True)
class Health:
    status: str                 # "ok" or "degraded"
    database: bool
    sandbox: bool | None        # None: cannot be told
    queued: int
    grading: int
    pending_scores: int
    watched_assignments: int


class ServiceHealth:
    def __init__(self, assignments: AssignmentStore, jobs: JobStore,
                 pending: PendingScoreStore, sandbox: Sandbox) -> None:
        self.assignments = assignments
        self.jobs = jobs
        self.pending = pending
        self.sandbox = sandbox

    def execute(self) -> Health:
        database = self.assignments.ping()
        sandbox = self.sandbox.ready()
        counts = self.jobs.counts() if database else {"queued": 0, "grading": 0}
        return Health(
            status="ok" if database and sandbox else "degraded",
            database=database, sandbox=sandbox,
            queued=counts["queued"], grading=counts["grading"],
            pending_scores=self.pending.count() if database else 0,
            watched_assignments=(sum(a.watch_enabled for a in self.assignments.list_all())
                                 if database else 0))
