# SPDX-License-Identifier: AGPL-3.0-or-later
"""Access to the deployment: one administrator secret.

Automation sends the secret itself as a bearer token. The web front end exchanges it once for a
session: a random value the browser keeps in an `HttpOnly` cookie, so the secret never stays in
the browser. Only a hash of the session value is stored. Failed logins are counted per client
in the database, and after `max_failures` within `window` more attempts are refused for the rest
of that window."""
from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import timedelta

from ...domain.session import Session
from ..errors import NotAuthenticated, TooManyAttempts
from ..ports import Clock, SessionStore


def hash_session(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


@dataclass(frozen=True)
class NewSession:
    value: str          # goes to the cookie, and nowhere else
    session: Session


class ManageSessions:
    def __init__(self, secret: str, sessions: SessionStore, clock: Clock,
                 ttl: timedelta = timedelta(hours=12), max_failures: int = 5,
                 window: timedelta = timedelta(minutes=15)) -> None:
        if not secret:
            raise ValueError("the administrator secret is missing")
        self._secret = secret
        self.sessions = sessions
        self.clock = clock
        self.ttl = ttl
        self.max_failures = max_failures
        self.window = window

    def __repr__(self) -> str:
        return f"{type(self).__name__}(ttl={self.ttl})"

    def is_secret(self, candidate: str) -> bool:
        """Constant-time comparison with the administrator secret."""
        return hmac.compare_digest(candidate.encode(), self._secret.encode())

    def login(self, candidate: str, client: str) -> NewSession:
        """A new session if `candidate` is the secret. Raises `TooManyAttempts` while the client
        is locked out (even with the right secret), `NotAuthenticated` if it is wrong."""
        now = self.clock.now()
        failures = self.sessions.failed_logins(client, now - self.window)
        if len(failures) >= self.max_failures:
            wait = int((failures[0] + self.window - now).total_seconds()) + 1
            raise TooManyAttempts("too many failed logins: try again later",
                                  retry_after=max(wait, 1))
        if not self.is_secret(candidate):
            self.sessions.add_failed_login(client, now)
            raise NotAuthenticated("wrong secret")
        value = secrets.token_urlsafe(32)
        session = Session(id_hash=hash_session(value), created_at=now,
                          expires_at=now + self.ttl)
        self.sessions.add(session)
        self.sessions.delete_expired(now)
        return NewSession(value=value, session=session)

    def current(self, value: str) -> Session:
        """The session of a cookie value. Raises `NotAuthenticated` if none or expired."""
        session = self.sessions.get(hash_session(value)) if value else None
        if session is None or session.expires_at <= self.clock.now():
            raise NotAuthenticated("no session or it expired: log in again")
        return session

    def logout(self, value: str) -> None:
        if value:
            self.sessions.delete(hash_session(value))
