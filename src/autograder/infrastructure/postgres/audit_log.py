# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from psycopg.types.json import Jsonb

from ...application.ports import AuditLog
from ...domain.audit import AuditEntry
from .connection import PostgresStore


class PostgresAuditLog(PostgresStore, AuditLog):
    def add(self, entry: AuditEntry) -> None:
        self._run("INSERT INTO audit_log (action, organization, classroom, slug, details) "
                  "VALUES (%s, %s, %s, %s, %s)",
                  (entry.action, entry.organization, entry.classroom, entry.slug,
                   Jsonb(entry.details)))

    def find(self, organization: str | None = None, limit: int = 100) -> list[AuditEntry]:
        if organization is None:
            rows = self._all("SELECT * FROM audit_log ORDER BY at DESC, id DESC LIMIT %s",
                             (limit,))
        else:
            rows = self._all("SELECT * FROM audit_log WHERE organization = %s "
                             "ORDER BY at DESC, id DESC LIMIT %s", (organization, limit))
        return [AuditEntry(**r) for r in rows]
