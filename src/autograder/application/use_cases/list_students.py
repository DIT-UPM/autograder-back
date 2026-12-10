# SPDX-License-Identifier: AGPL-3.0-or-later
"""The students who accepted an assignment."""
from __future__ import annotations

from ...domain.submission import StudentRepository
from ..ports import AssignmentStore, Organizations
from .manage_assignments import not_configured


class ListStudents:
    def __init__(self, assignments: AssignmentStore, organizations: Organizations) -> None:
        self.assignments = assignments
        self.organizations = organizations

    def execute(self, organization: str, classroom: str, slug: str) -> list[StudentRepository]:
        assignment = self.assignments.get(organization, classroom, slug)
        if assignment is None:
            raise not_configured(organization, classroom, slug)
        return self.organizations.platform(organization).student_repositories(assignment)
