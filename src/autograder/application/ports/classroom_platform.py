# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from ...domain.assignment import Assignment, DeclaredAssignment
from ...domain.score import GradingReport, PendingScore, SaveStatus
from ...domain.submission import StudentRepository
from ..errors import DeclaredAssignmentNotFound


class ClassroomPlatform(ABC):
    """The platform where teachers declare classrooms and assignments and read the scores
    (Classroom 50 for now).

    Failures to reach it raise `ExternalServiceError`."""

    name: str = "classroom platform"

    @abstractmethod
    def check_access(self) -> None:
        """Raises `ExternalServiceError` if the platform cannot be read with the credentials."""

    @abstractmethod
    def list_classrooms(self) -> list[str]:
        """Slugs of the classrooms that declare assignments."""

    @abstractmethod
    def declared_assignments(self, classroom: str) -> list[DeclaredAssignment]:
        """The assignments a classroom declares. Raises `ClassroomNotFound`."""

    def declared_assignment(self, classroom: str, slug: str) -> DeclaredAssignment:
        """One declared assignment. Raises `DeclaredAssignmentNotFound`."""
        for declared in self.declared_assignments(classroom):
            if declared.slug == slug:
                return declared
        raise DeclaredAssignmentNotFound(f"assignment {slug} is not declared in {classroom}",
                                         classroom=classroom, assignment=slug)

    @abstractmethod
    def student_repository(self, assignment: Assignment, user: str) -> str:
        """Name of a student's repository for an assignment."""

    @abstractmethod
    def student_repositories(self, assignment: Assignment) -> list[StudentRepository]:
        """The students who accepted the assignment, most recent push first."""

    @abstractmethod
    def result_record(self, report: GradingReport) -> dict[str, Any]:
        """The platform's record of a grading run (attached to the Release, saved as score)."""

    @abstractmethod
    def save_scores(self, classroom: str,
                    scores: list[PendingScore]) -> dict[tuple[str, str, str], SaveStatus]:
        """Writes the scores of one classroom at once. Returns, per (classroom, assignment,
        user), whether the score is new, updated, or kept (a teacher's manual score that is not
        overwritten unless the score was forced)."""
