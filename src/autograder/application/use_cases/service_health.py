# SPDX-License-Identifier: AGPL-3.0-or-later
"""Whether the service can work: storage, sandbox, organizations, and how much work is waiting.

The health check needs no credentials, so it gives counts only: never the organizations' names
or why their access fails (`GET /organizations` does, with credentials)."""
from __future__ import annotations

from dataclasses import dataclass

from ..ports import AssignmentStore, JobStore, Organizations, PendingScoreStore, Sandbox


@dataclass(frozen=True)
class Health:
    status: str                 # "ok" or "degraded"
    database: bool
    sandbox: bool | None        # None: cannot be told
    organizations: int
    organizations_failing: int  # whose access does not work, as last checked
    queued: int
    grading: int
    pending_scores: int
    watched_assignments: int


class ServiceHealth:
    def __init__(self, assignments: AssignmentStore, jobs: JobStore,
                 pending: PendingScoreStore, sandbox: Sandbox,
                 organizations: Organizations) -> None:
        self.assignments = assignments
        self.jobs = jobs
        self.pending = pending
        self.sandbox = sandbox
        self.organizations = organizations

    def execute(self) -> Health:
        database = self.assignments.ping()
        sandbox = self.sandbox.ready()
        names = self.organizations.names()
        failing = sum(self.organizations.status(n).ok is False for n in names)
        counts = self.jobs.counts() if database else {"queued": 0, "grading": 0}
        return Health(
            status="ok" if database and sandbox and not failing else "degraded",
            database=database, sandbox=sandbox,
            organizations=len(names), organizations_failing=failing,
            queued=counts["queued"], grading=counts["grading"],
            pending_scores=self.pending.count() if database else 0,
            watched_assignments=(sum(a.watch_enabled for a in self.assignments.list_all())
                                 if database else 0))
