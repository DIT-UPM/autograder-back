# SPDX-License-Identifier: AGPL-3.0-or-later
"""Errors the use cases raise. Each has a machine-readable `code`, an English `message` and
`params`, so that the API can return them as they are and the front end can translate them."""
from __future__ import annotations

from typing import Any


class AppError(Exception):
    code = "error"

    def __init__(self, message: str, **params: Any) -> None:
        super().__init__(message)
        self.message = message
        self.params = params


class NotFound(AppError):
    code = "not_found"


class OrganizationNotFound(NotFound):
    """The organization is not one this deployment serves."""
    code = "organization_not_found"


class AssignmentNotConfigured(NotFound):
    code = "assignment_not_configured"


class ClassroomNotFound(NotFound):
    code = "classroom_not_found"


class DeclaredAssignmentNotFound(NotFound):
    """The classroom platform does not declare that assignment."""
    code = "declared_assignment_not_found"


class JobNotFound(NotFound):
    code = "job_not_found"


class NotAuthenticated(AppError):
    """Missing or wrong credentials."""
    code = "unauthorized"


class TooManyAttempts(AppError):
    """Too many failed logins: wait before trying again."""
    code = "too_many_attempts"

    def __init__(self, message: str, *, retry_after: int) -> None:
        super().__init__(message, retry_after=retry_after)
        self.retry_after = retry_after


class InvalidRequest(AppError):
    code = "invalid_request"


class AssignmentNotGradable(InvalidRequest):
    code = "assignment_not_gradable"


class InvalidTests(InvalidRequest):
    """A test definition (visible or hidden) is not valid."""
    code = "invalid_tests"


class HiddenTestNameClash(InvalidRequest):
    code = "hidden_test_name_clash"


class TemplateUnavailable(InvalidRequest):
    """The template, or its tests, could not be read."""
    code = "template_unavailable"


class TemplateConfigError(InvalidRequest):
    """The template has no valid grader configuration."""
    code = "template_config_error"


class ExternalServiceError(AppError):
    """A service the grader depends on (GitHub, the classroom platform) failed."""
    code = "external_service_error"

    def __init__(self, message: str, *, service: str, status: int = 0) -> None:
        super().__init__(message, service=service, status=status)
        self.service = service
        self.status = status


class ScoresNotSaved(ExternalServiceError):
    code = "scores_not_saved"


class GradingError(AppError):
    code = "grading_error"


class SubmissionTooLarge(GradingError):
    """The repository, or what it extracts to, is larger than the grader accepts."""
    code = "submission_too_large"


class SandboxError(AppError):
    code = "sandbox_error"
