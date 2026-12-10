# SPDX-License-Identifier: AGPL-3.0-or-later
"""API authentication: a static bearer token (GRADER_API_TOKEN).

In the API docs (/docs), press **Authorize** and paste the token once to try every endpoint.
"""
from __future__ import annotations

import hmac
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .errors import Unauthorized

bearer = HTTPBearer(auto_error=False, description="The service's GRADER_API_TOKEN")


def require_token(
        request: Request,
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]) -> None:
    expected: str = request.app.state.api_token
    if credentials is None or not hmac.compare_digest(credentials.credentials, expected):
        raise Unauthorized("missing or invalid API token")
