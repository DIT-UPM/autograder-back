# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reading the grading queue and its history."""
from __future__ import annotations

from ...domain.job import Job
from ..errors import JobNotFound
from ..ports import JobStore


class QueryJobs:
    def __init__(self, jobs: JobStore) -> None:
        self.jobs = jobs

    def find(self, classroom: str | None = None, slug: str | None = None,
             username: str | None = None, status: str | None = None,
             limit: int = 100) -> list[Job]:
        return self.jobs.find(classroom, slug, username, status, limit)

    def get(self, ident: str) -> Job:
        job = self.jobs.get(ident)
        if job is None:
            raise JobNotFound("job not found", job=ident)
        return job
