# SPDX-License-Identifier: AGPL-3.0-or-later
"""Grading jobs: the queue and its history."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

JobStatus = Literal["queued", "grading", "done", "error"]
JobSource = Literal["api", "watch"]


@dataclass
class Job:
    id: str
    organization: str
    classroom: str
    slug: str
    username: str
    source: str
    status: str
    force: bool = False
    until: str | None = None
    created_at: datetime | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    commit: str | None = None
    points: int | None = None
    max_points: int | None = None
    late: bool | None = None
    release_url: str | None = None
    outcome: str | None = None
    summary: dict[str, Any] | None = None
    error: str | None = None
