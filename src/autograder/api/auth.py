# SPDX-License-Identifier: AGPL-3.0-or-later
"""API authentication: the administrator secret (`GRADER_API_TOKEN`).

* Automation sends it as `Authorization: Bearer <secret>`. In the API docs (/docs), press
  **Authorize** and paste it once to try every endpoint.
* The web front end logs in once (`POST /session`) and gets a session cookie (`HttpOnly`,
  `Secure`, `SameSite=Strict`), so the browser never keeps the secret. Requests that change
  something with that cookie must also send `X-Requested-With: autograder`: another site cannot
  add that header without the browser asking this service first (CORS), which it refuses.
"""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import APIKeyCookie, HTTPAuthorizationCredentials, HTTPBearer

from ..application.errors import NotAuthenticated
from .dependencies import ServicesDep

SESSION_COOKIE = "autograder_session"
CSRF_HEADER = "X-Requested-With"
CSRF_VALUE = "autograder"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

bearer = HTTPBearer(auto_error=False, description="The service's GRADER_API_TOKEN")
session_cookie = APIKeyCookie(name=SESSION_COOKIE, auto_error=False,
                              description="The session of the web front end (POST /session)")


def require_access(
        request: Request, services: ServicesDep,
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
        cookie: Annotated[str | None, Depends(session_cookie)]) -> None:
    if credentials is not None:
        if not services.sessions.is_secret(credentials.credentials):
            raise NotAuthenticated("invalid API token")
        return
    if not cookie:
        raise NotAuthenticated("missing API token or session")
    services.sessions.current(cookie)
    if request.method not in SAFE_METHODS and request.headers.get(CSRF_HEADER) != CSRF_VALUE:
        raise NotAuthenticated(f"requests with the session cookie must send "
                               f"{CSRF_HEADER}: {CSRF_VALUE}")


def client_of(request: Request) -> str:
    """Who is logging in, for counting failures: the address the request came from."""
    return request.client.host if request.client else "unknown"
