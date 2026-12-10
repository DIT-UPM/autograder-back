# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from datetime import datetime, timedelta

from ...application.ports import SessionStore
from ...domain.session import Session
from .connection import PostgresStore


class PostgresSessionStore(PostgresStore, SessionStore):
    def add(self, session: Session) -> None:
        self._run("INSERT INTO sessions (id_hash, created_at, expires_at) VALUES (%s, %s, %s)",
                  (session.id_hash, session.created_at, session.expires_at))

    def get(self, id_hash: str) -> Session | None:
        row = self._one("SELECT * FROM sessions WHERE id_hash = %s AND expires_at > now()",
                        (id_hash,))
        return Session(**row) if row else None

    def delete(self, id_hash: str) -> None:
        self._run("DELETE FROM sessions WHERE id_hash = %s", (id_hash,))

    def delete_expired(self, now: datetime) -> int:
        removed = self._run("DELETE FROM sessions WHERE expires_at <= %s", (now,))
        self._run("DELETE FROM failed_logins WHERE at < %s", (now - timedelta(days=1),))
        return removed

    def add_failed_login(self, client: str, at: datetime) -> None:
        self._run("INSERT INTO failed_logins (client, at) VALUES (%s, %s)", (client, at))

    def failed_logins(self, client: str, since: datetime) -> list[datetime]:
        rows = self._all("SELECT at FROM failed_logins WHERE client = %s AND at > %s "
                         "ORDER BY at", (client, since))
        return [r["at"] for r in rows]
