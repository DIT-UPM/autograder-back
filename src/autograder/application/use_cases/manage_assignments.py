# SPDX-License-Identifier: AGPL-3.0-or-later
"""Adding, reading, changing and removing the assignments this service grades."""
from __future__ import annotations

from ...domain.assignment import Assignment
from ..errors import AssignmentNotConfigured
from ..ports import AssignmentStore
from .check_assignment import CheckAssignment


def not_configured(classroom: str, slug: str) -> AssignmentNotConfigured:
    return AssignmentNotConfigured(f"assignment {classroom}/{slug} is not configured",
                                   classroom=classroom, assignment=slug)


class ManageAssignments:
    def __init__(self, assignments: AssignmentStore, check: CheckAssignment) -> None:
        self.assignments = assignments
        self.check = check

    def list_all(self) -> list[Assignment]:
        return self.assignments.list_all()

    def get(self, classroom: str, slug: str) -> Assignment:
        found = self.assignments.get(classroom, slug)
        if found is None:
            raise not_configured(classroom, slug)
        return found

    def put(self, classroom: str, slug: str, template: str, ref: str = "main",
            publish_release: bool = True, save_score: bool = True
            ) -> tuple[Assignment, list[str]]:
        """Checks and saves an assignment. Its hidden tests and watch settings are kept."""
        existing = self.assignments.get(classroom, slug)
        warnings = self.check.execute(classroom, slug, template, ref,
                                      existing.hidden_tests if existing else None)
        saved = self.assignments.upsert(classroom, slug, template, ref, publish_release,
                                        save_score)
        return saved, warnings

    def delete(self, classroom: str, slug: str) -> None:
        if not self.assignments.delete(classroom, slug):
            raise not_configured(classroom, slug)
