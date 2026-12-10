# SPDX-License-Identifier: AGPL-3.0-or-later
"""Hidden tests: the tests only the grader runs, stored with the assignment."""
from __future__ import annotations

from dataclasses import replace
from typing import Any

from ...domain.assignment import Assignment
from ..errors import (
    ExternalServiceError,
    HiddenTestNameClash,
    InvalidTests,
    TemplateConfigError,
    TemplateUnavailable,
)
from ..ports import AssignmentStore, LanguagePlugin, Workspace
from .manage_assignments import not_configured


class ManageHiddenTests:
    def __init__(self, assignments: AssignmentStore, workspace: Workspace,
                 plugin: LanguagePlugin) -> None:
        self.assignments = assignments
        self.workspace = workspace
        self.plugin = plugin

    def _get(self, classroom: str, slug: str) -> Assignment:
        found = self.assignments.get(classroom, slug)
        if found is None:
            raise not_configured(classroom, slug)
        return found

    def get(self, classroom: str, slug: str) -> tuple[list[dict[str, Any]], int]:
        """(tests, total points)."""
        tests = self._get(classroom, slug).hidden_tests or []
        return tests, sum(int(t.get("points", 0)) for t in tests)

    def put(self, classroom: str, slug: str,
            tests: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
        """Validates and replaces the hidden tests. Returns (tests, total points)."""
        candidate = replace(self._get(classroom, slug), hidden_tests=tests)
        hidden = self.plugin.parse_tests(tests, hidden=True)
        try:
            template = self.workspace.template(candidate)
            visible = self.plugin.load_tests(template.dir, candidate.grader_dir,
                                             template.settings)
        except (ExternalServiceError, TemplateConfigError, InvalidTests) as exc:
            raise TemplateUnavailable(str(exc), classroom=classroom, assignment=slug) from None
        repeated = sorted({t.name for t in hidden} & {t.name for t in visible})
        if repeated:
            raise HiddenTestNameClash(f"names already used by visible tests: {repeated}",
                                      names=repeated)
        self.assignments.set_hidden_tests(classroom, slug, tests)
        return tests, sum(t.points for t in hidden)

    def delete(self, classroom: str, slug: str) -> None:
        self._get(classroom, slug)
        self.assignments.set_hidden_tests(classroom, slug, None)
