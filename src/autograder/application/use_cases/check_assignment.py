# SPDX-License-Identifier: AGPL-3.0-or-later
"""Checking that an assignment can be graded before it is saved.

It can be graded when the platform declares it, it is individual, and its template's tests
load. It still uses the platform's own autograder, or its points not adding up, are warnings."""
from __future__ import annotations

from typing import Any

from ...domain.assignment import Assignment, DeclaredAssignment
from ..errors import (
    AssignmentNotGradable,
    ExternalServiceError,
    InvalidTests,
    NotFound,
    TemplateConfigError,
)
from ..ports import ClassroomPlatform, LanguagePlugin, Workspace


class CheckAssignment:
    def __init__(self, platform: ClassroomPlatform, workspace: Workspace,
                 plugin: LanguagePlugin) -> None:
        self.platform = platform
        self.workspace = workspace
        self.plugin = plugin

    def execute(self, classroom: str, slug: str, template: str, ref: str,
                hidden: list[dict[str, Any]] | None = None,
                declared: DeclaredAssignment | None = None) -> list[str]:
        """Returns warnings; raises `AssignmentNotGradable` if it cannot be graded at all."""
        if declared is None:
            try:
                declared = self.platform.declared_assignment(classroom, slug)
            except (NotFound, ExternalServiceError) as exc:
                raise AssignmentNotGradable(
                    f"{self.platform.name} assignment not found: {exc.message}",
                    classroom=classroom, assignment=slug) from None
        if not declared.individual:
            raise AssignmentNotGradable("only individual assignments can be graded for now",
                                        classroom=classroom, assignment=slug)
        warnings = []
        if declared.uses_platform_autograder:
            warnings.append("the assignment does not have \"Do not use the built-in autograder\":"
                            " every push spends Actions minutes on the Classroom 50 autograder")
        if declared.grading_mode not in (None, "manual"):
            warnings.append("the assignment's grading mode is not \"manual\"")
        candidate = Assignment(classroom=classroom, slug=slug, template=template, ref=ref,
                               hidden_tests=hidden)
        try:
            tmpl = self.workspace.template(candidate)
            visible = self.plugin.load_tests(tmpl.dir, candidate.grader_dir, tmpl.settings)
            extra = self.plugin.parse_tests(hidden, hidden=True) if hidden else []
        except (ExternalServiceError, TemplateConfigError, InvalidTests) as exc:
            raise AssignmentNotGradable(f"the template's tests could not be loaded: {exc}",
                                        classroom=classroom, assignment=slug) from None
        warnings += self.plugin.warnings(visible, extra)
        total = sum(t.points for t in visible) + sum(t.points for t in extra)
        if declared.max_points is not None and declared.max_points != total:
            warnings.append(f"Classroom 50 expects {declared.max_points} points but the tests add "
                            f"up to {total}")
        return warnings
