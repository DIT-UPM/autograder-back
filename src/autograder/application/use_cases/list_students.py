# SPDX-License-Identifier: AGPL-3.0-or-later
"""The students who accepted an assignment."""
from __future__ import annotations

from ...domain.submission import StudentRepository
from ..ports import AssignmentStore, ClassroomPlatform
from .manage_assignments import not_configured


class ListStudents:
    def __init__(self, assignments: AssignmentStore, platform: ClassroomPlatform) -> None:
        self.assignments = assignments
        self.platform = platform

    def execute(self, classroom: str, slug: str) -> list[StudentRepository]:
        assignment = self.assignments.get(classroom, slug)
        if assignment is None:
            raise not_configured(classroom, slug)
        return self.platform.student_repositories(assignment)
