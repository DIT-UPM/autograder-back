# SPDX-License-Identifier: AGPL-3.0-or-later
"""Asking for submissions to be graded: one queued job per student."""
from __future__ import annotations

from dataclasses import dataclass

from ..errors import AssignmentNotConfigured
from ..ports import AssignmentStore, ClassroomPlatform
from .enqueue_job import EnqueueJob


@dataclass(frozen=True)
class GradingRequest:
    jobs: list[str]               # ids of the queued jobs
    students: int                 # students the request covered
    already_queued: list[str]     # students who already had a job waiting


class RequestGrading:
    def __init__(self, assignments: AssignmentStore, platform: ClassroomPlatform,
                 enqueue: EnqueueJob) -> None:
        self.assignments = assignments
        self.platform = platform
        self.enqueue = enqueue

    def execute(self, classroom: str, slug: str, students: list[str] | None = None,
                until: str | None = None, force: bool = False) -> GradingRequest:
        """Without `students`, every student who accepted the assignment."""
        assignment = self.assignments.get(classroom, slug)
        if assignment is None:
            raise AssignmentNotConfigured(
                f"assignment {classroom}/{slug} is not configured: add it with "
                "PUT /assignments/{classroom}/{assignment}", classroom=classroom, assignment=slug)
        if not students:
            students = [s.user for s in self.platform.student_repositories(assignment)]
        jobs, already = [], []
        for user in students:
            ident = self.enqueue.execute(assignment, user, force=force, until=until)
            if ident:
                jobs.append(ident)
            else:
                already.append(user)
        return GradingRequest(jobs=jobs, students=len(students), already_queued=already)
