# SPDX-License-Identifier: AGPL-3.0-or-later
"""Turning GitHub client errors into the application's errors."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from ...application.errors import ExternalServiceError
from .client import GitHubError


def external(exc: GitHubError) -> ExternalServiceError:
    return ExternalServiceError(str(exc), service="GitHub", status=exc.status)


@contextmanager
def github_errors() -> Iterator[None]:
    try:
        yield
    except GitHubError as exc:
        raise external(exc) from None
