# SPDX-License-Identifier: AGPL-3.0-or-later
"""The job runner: takes the oldest queued job and grades it."""
from __future__ import annotations

import logging

from ..errors import AssignmentNotConfigured
from ..ports import AssignmentStore, JobStore
from .grade_submission import GradeSubmission

log = logging.getLogger(__name__)


class ProcessNextJob:
    def __init__(self, jobs: JobStore, assignments: AssignmentStore,
                 grade: GradeSubmission) -> None:
        self.jobs = jobs
        self.assignments = assignments
        self.grade = grade

    def execute(self) -> bool:
        """Grades the next queued job. Returns False if the queue was empty. A failing
        submission (or organization) marks its job as failed; it never raises."""
        job = self.jobs.claim()
        if job is None:
            return False
        where = f"{job.organization}/{job.classroom}/{job.slug}"
        try:
            assignment = self.assignments.get(job.organization, job.classroom, job.slug)
            if assignment is None:
                raise AssignmentNotConfigured(
                    f"assignment {where} no longer exists", organization=job.organization,
                    classroom=job.classroom, assignment=job.slug)
            summary = self.grade.execute(assignment, job.username, until=job.until,
                                         force=job.force)
            self.jobs.finish(job.id, summary)
            log.info("%s %s: %s %s", where, job.username, summary.get("status"),
                     f"{summary.get('points')}/{summary.get('max_points')}"
                     if "points" in summary else "")
        except Exception as exc:  # a failing submission never stops the service
            log.exception("failure grading %s %s", where, job.username)
            self.jobs.fail(job.id, str(exc) or type(exc).__name__)
        return True
