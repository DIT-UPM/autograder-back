# SPDX-License-Identifier: AGPL-3.0-or-later
"""The audit log: a record of the sensitive actions, with what was done and when."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

AuditAction = Literal["hidden_tests_set", "hidden_tests_removed", "assignment_removed",
                      "grading_forced"]


@dataclass(frozen=True)
class AuditEntry:
    action: str
    organization: str
    classroom: str
    slug: str
    details: dict[str, Any] = field(default_factory=dict)
    id: int | None = None
    at: datetime | None = None
