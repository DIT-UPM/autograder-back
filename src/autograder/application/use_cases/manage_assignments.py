# SPDX-License-Identifier: AGPL-3.0-or-later
"""Adding, reading, changing and removing the assignments this service grades."""
from __future__ import annotations

from ...domain.assignment import Assignment
from ...domain.audit import AuditEntry
from ..errors import AssignmentNotConfigured
from ..ports import AssignmentStore, AuditLog
from .check_assignment import CheckAssignment


def not_configured(organization: str, classroom: str, slug: str) -> AssignmentNotConfigured:
    return AssignmentNotConfigured(
        f"assignment {organization}/{classroom}/{slug} is not configured",
        organization=organization, classroom=classroom, assignment=slug)


class ManageAssignments:
    def __init__(self, assignments: AssignmentStore, check: CheckAssignment,
                 audit: AuditLog) -> None:
        self.assignments = assignments
        self.check = check
        self.audit = audit

    def list_all(self, organization: str | None = None,
                 classroom: str | None = None) -> list[Assignment]:
        return [a for a in self.assignments.list_all(organization)
                if classroom is None or a.classroom == classroom]

    def get(self, organization: str, classroom: str, slug: str) -> Assignment:
        found = self.assignments.get(organization, classroom, slug)
        if found is None:
            raise not_configured(organization, classroom, slug)
        return found

    def put(self, organization: str, classroom: str, slug: str, template: str,
            ref: str = "main", publish_release: bool = True, save_score: bool = True
            ) -> tuple[Assignment, list[str]]:
        """Checks and saves an assignment. Its hidden tests and watch settings are kept."""
        existing = self.assignments.get(organization, classroom, slug)
        warnings = self.check.execute(organization, classroom, slug, template, ref,
                                      existing.hidden_tests if existing else None)
        saved = self.assignments.upsert(organization, classroom, slug, template, ref,
                                        publish_release, save_score)
        return saved, warnings

    def delete(self, organization: str, classroom: str, slug: str) -> None:
        existing = self.assignments.get(organization, classroom, slug)
        if existing is None or not self.assignments.delete(organization, classroom, slug):
            raise not_configured(organization, classroom, slug)
        self.audit.add(AuditEntry(
            action="assignment_removed", organization=organization, classroom=classroom,
            slug=slug, details={"template": existing.template,
                                "hidden_tests": len(existing.hidden_tests or [])}))
