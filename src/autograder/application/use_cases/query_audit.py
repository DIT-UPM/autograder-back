# SPDX-License-Identifier: AGPL-3.0-or-later
"""Reading the audit log."""
from __future__ import annotations

from ...domain.audit import AuditEntry
from ..ports import AuditLog


class QueryAudit:
    def __init__(self, audit: AuditLog) -> None:
        self.audit = audit

    def find(self, organization: str | None = None, limit: int = 100) -> list[AuditEntry]:
        return self.audit.find(organization, limit)
