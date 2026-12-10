# SPDX-License-Identifier: AGPL-3.0-or-later
"""Asking for submissions to be graded: one queued job per student."""
from __future__ import annotations

from dataclasses import dataclass

from ...domain.audit import AuditEntry
from ..ports import AssignmentStore, AuditLog, Organizations
from .enqueue_job import EnqueueJob
from .manage_assignments import not_configured


@dataclass(frozen=True)
class GradingRequest:
    jobs: list[str]               # ids of the queued jobs
    students: int                 # students the request covered
    already_queued: list[str]     # students who already had a job waiting


class RequestGrading:
    def __init__(self, assignments: AssignmentStore, organizations: Organizations,
                 enqueue: EnqueueJob, audit: AuditLog) -> None:
        self.assignments = assignments
        self.organizations = organizations
        self.enqueue = enqueue
        self.audit = audit

    def execute(self, organization: str, classroom: str, slug: str,
                students: list[str] | None = None, until: str | None = None,
                force: bool = False) -> GradingRequest:
        """Without `students`, every student who accepted the assignment. `force` grades again
        and overwrites a teacher's manual scores, so it goes to the audit log."""
        assignment = self.assignments.get(organization, classroom, slug)
        if assignment is None:
            raise not_configured(organization, classroom, slug)
        everyone = not students
        if not students:
            platform = self.organizations.platform(organization)
            students = [s.user for s in platform.student_repositories(assignment)]
        jobs, already = [], []
        for user in students:
            ident = self.enqueue.execute(assignment, user, force=force, until=until)
            if ident:
                jobs.append(ident)
            else:
                already.append(user)
        if force:
            self.audit.add(AuditEntry(
                action="grading_forced", organization=organization, classroom=classroom,
                slug=slug, details={"students": "all" if everyone else students,
                                    "jobs": len(jobs), "until": until}))
        return GradingRequest(jobs=jobs, students=len(students), already_queued=already)
