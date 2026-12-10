# SPDX-License-Identifier: AGPL-3.0-or-later
"""Hidden tests: the tests only the grader runs, stored with the assignment. Every change goes to
the audit log."""
from __future__ import annotations

from dataclasses import replace
from typing import Any

from ...domain.assignment import Assignment
from ...domain.audit import AuditEntry
from ..errors import (
    ExternalServiceError,
    HiddenTestNameClash,
    InvalidTests,
    TemplateConfigError,
    TemplateUnavailable,
)
from ..ports import AssignmentStore, AuditLog, LanguagePlugin, Workspace
from .manage_assignments import not_configured


class ManageHiddenTests:
    def __init__(self, assignments: AssignmentStore, workspace: Workspace,
                 plugin: LanguagePlugin, audit: AuditLog) -> None:
        self.assignments = assignments
        self.workspace = workspace
        self.plugin = plugin
        self.audit = audit

    def _get(self, organization: str, classroom: str, slug: str) -> Assignment:
        found = self.assignments.get(organization, classroom, slug)
        if found is None:
            raise not_configured(organization, classroom, slug)
        return found

    def get(self, organization: str, classroom: str,
            slug: str) -> tuple[list[dict[str, Any]], int]:
        """(tests, total points)."""
        tests = self._get(organization, classroom, slug).hidden_tests or []
        return tests, sum(int(t.get("points", 0)) for t in tests)

    def put(self, organization: str, classroom: str, slug: str,
            tests: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
        """Validates and replaces the hidden tests. Returns (tests, total points)."""
        current = self._get(organization, classroom, slug)
        candidate = replace(current, hidden_tests=tests)
        hidden = self.plugin.parse_tests(tests, hidden=True)
        try:
            template = self.workspace.template(candidate)
            visible = self.plugin.load_tests(template.dir, candidate.grader_dir,
                                             template.settings)
        except (ExternalServiceError, TemplateConfigError, InvalidTests) as exc:
            raise TemplateUnavailable(str(exc), organization=organization, classroom=classroom,
                                      assignment=slug) from None
        repeated = sorted({t.name for t in hidden} & {t.name for t in visible})
        if repeated:
            raise HiddenTestNameClash(f"names already used by visible tests: {repeated}",
                                      names=repeated)
        self.assignments.set_hidden_tests(organization, classroom, slug, tests)
        points = sum(t.points for t in hidden)
        # Names and points only: the log never holds a hidden test's input or expected output.
        self.audit.add(AuditEntry(
            action="hidden_tests_set", organization=organization, classroom=classroom,
            slug=slug, details={"before": len(current.hidden_tests or []), "after": len(tests),
                                "points": points, "names": [t.name for t in hidden]}))
        return tests, points

    def delete(self, organization: str, classroom: str, slug: str) -> None:
        current = self._get(organization, classroom, slug)
        self.assignments.set_hidden_tests(organization, classroom, slug, None)
        self.audit.add(AuditEntry(
            action="hidden_tests_removed", organization=organization, classroom=classroom,
            slug=slug, details={"before": len(current.hidden_tests or [])}))
