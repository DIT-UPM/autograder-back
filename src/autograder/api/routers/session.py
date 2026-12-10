# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status

from ..auth import SESSION_COOKIE, client_of, session_cookie
from ..dependencies import ServicesDep
from ..errors import ERROR_RESPONSES
from ..presenters import session_out
from ..schemas import LoginIn, SessionOut
from ..tags import SESSION_ENDPOINT, SESSION_TAG

session_router = APIRouter(prefix=SESSION_ENDPOINT, tags=[SESSION_TAG],
                           responses=ERROR_RESPONSES)

CookieDep = Annotated[str | None, Depends(session_cookie)]


@session_router.post(
    "", response_model=SessionOut, summary="Log in",
    description="Exchanges the administrator secret for a session cookie (`HttpOnly`, `Secure`, "
                "`SameSite=Strict`). With the cookie, requests that change something must also "
                "send `X-Requested-With: autograder`. After 5 wrong secrets in 15 minutes, "
                "logins from the same address are refused for a while (`too_many_attempts`, "
                "with `Retry-After`).")
def login(services: ServicesDep, request: Request, response: Response,
          body: LoginIn) -> SessionOut:
    new = services.sessions.login(body.secret, client_of(request))
    response.set_cookie(
        SESSION_COOKIE, new.value, httponly=True, samesite="strict", path="/",
        secure=bool(getattr(request.app.state, "cookie_secure", True)),
        max_age=int((new.session.expires_at - new.session.created_at).total_seconds()))
    return session_out(new.session)


@session_router.get("", response_model=SessionOut, summary="The current session",
                    description="`unauthorized` if there is none or it expired.")
def current(services: ServicesDep, cookie: CookieDep) -> SessionOut:
    return session_out(services.sessions.current(cookie or ""))


@session_router.delete("", status_code=status.HTTP_204_NO_CONTENT, summary="Log out")
def logout(services: ServicesDep, cookie: CookieDep) -> Response:
    services.sessions.logout(cookie or "")
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response
