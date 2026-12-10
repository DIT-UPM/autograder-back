# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from abc import ABC, abstractmethod
from contextlib import AbstractContextManager

from ...domain.assignment import Assignment
from ...domain.submission import PreparedSubmission, Submission, Template


class Workspace(ABC):
    """The grader's local folders: extracted templates and submissions being graded."""

    @abstractmethod
    def template(self, assignment: Assignment) -> Template:
        """The assignment's template at the current commit of its ref. Raises
        `TemplateConfigError` if it has no grader configuration."""

    @abstractmethod
    def tests_fingerprint(self, template: Template, grader_dir: str) -> str:
        """Changes whenever anything in the template's grader folder changes."""

    @abstractmethod
    def prepare(self, submission: Submission, template: Template, grader_dir: str,
                grader_files: dict[str, bytes]) -> AbstractContextManager[PreparedSubmission]:
        """The student's code with the template's grader folder and protected files put back
        (they always come from the template), and `grader_files` written into the grader folder.
        Removed when the context ends."""
