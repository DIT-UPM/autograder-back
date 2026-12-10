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
        submission marks its job as failed; it never raises."""
        job = self.jobs.claim()
        if job is None:
            return False
        try:
            assignment = self.assignments.get(job.classroom, job.slug)
            if assignment is None:
                raise AssignmentNotConfigured(
                    f"assignment {job.classroom}/{job.slug} no longer exists",
                    classroom=job.classroom, assignment=job.slug)
            summary = self.grade.execute(assignment, job.username, until=job.until,
                                         force=job.force)
            self.jobs.finish(job.id, summary)
            log.info("%s/%s %s: %s %s", job.classroom, job.slug, job.username,
                     summary.get("status"),
                     f"{summary.get('points')}/{summary.get('max_points')}"
                     if "points" in summary else "")
        except Exception as exc:  # a failing submission never stops the service
            log.exception("failure grading %s", job.username)
            self.jobs.fail(job.id, str(exc) or type(exc).__name__)
        return True
