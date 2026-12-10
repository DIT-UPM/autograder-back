# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

import uuid
from typing import Any

from psycopg.types.json import Jsonb

from ...application.ports import JobStore
from ...domain.job import Job
from .connection import PostgresStore


class PostgresJobStore(PostgresStore, JobStore):
    def enqueue(self, organization: str, classroom: str, slug: str, username: str,
                force: bool = False, until: str | None = None,
                source: str = "api") -> str | None:
        ident = uuid.uuid4().hex[:12]
        row = self._one(
            """INSERT INTO jobs (id, organization, classroom, slug, username, force, until,
                                 source, status)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'queued')
               ON CONFLICT (organization, classroom, slug, lower(username))
               WHERE status = 'queued' DO NOTHING RETURNING id""",
            (ident, organization, classroom, slug, username, force, until, source))
        return row["id"] if row else None

    def claim(self) -> Job | None:
        """Safe with many workers: SKIP LOCKED."""
        row = self._one(
            """UPDATE jobs SET status = 'grading', started_at = now()
               WHERE id = (SELECT id FROM jobs WHERE status = 'queued'
                           ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1)
               RETURNING *""")
        return Job(**row) if row else None

    def finish(self, ident: str, summary: dict[str, Any]) -> None:
        self._run(
            """UPDATE jobs SET status = 'done', finished_at = now(), commit = %s,
                      points = %s, max_points = %s, late = %s, release_url = %s,
                      outcome = %s, summary = %s
               WHERE id = %s""",
            (summary.get("commit"), summary.get("points"), summary.get("max_points"),
             summary.get("late"), summary.get("release"), summary.get("status"),
             Jsonb(summary), ident))

    def fail(self, ident: str, error: str) -> None:
        self._run("UPDATE jobs SET status = 'error', finished_at = now(), error = %s "
                  "WHERE id = %s", (error[:4000], ident))

    def requeue_interrupted(self) -> int:
        with self.pool.connection() as conn, conn.transaction():
            # If the student has queued again meanwhile, the interrupted job is redundant.
            conn.execute(
                """UPDATE jobs j SET status = 'error', finished_at = now(),
                          error = 'interrupted; superseded by a newer queued job'
                   WHERE status = 'grading' AND EXISTS (
                       SELECT 1 FROM jobs q WHERE q.status = 'queued'
                       AND q.organization = j.organization AND q.classroom = j.classroom
                       AND q.slug = j.slug
                       AND lower(q.username) = lower(j.username))""")
            cur = conn.execute("UPDATE jobs SET status = 'queued', started_at = NULL "
                               "WHERE status = 'grading'")
            return cur.rowcount

    def get(self, ident: str) -> Job | None:
        row = self._one("SELECT * FROM jobs WHERE id = %s", (ident,))
        return Job(**row) if row else None

    def find(self, organization: str | None = None, classroom: str | None = None,
             slug: str | None = None, username: str | None = None, status: str | None = None,
             limit: int = 100) -> list[Job]:
        conditions: list[str] = []
        params: list[Any] = []
        for column, value in (("organization", organization), ("classroom", classroom),
                              ("slug", slug), ("status", status)):
            if value:
                conditions.append(f"{column} = %s")
                params.append(value)
        if username:
            conditions.append("lower(username) = lower(%s)")
            params.append(username)
        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        rows = self._all(f"SELECT * FROM jobs {where} ORDER BY created_at DESC LIMIT %s",
                         (*params, limit))
        return [Job(**r) for r in rows]

    def counts(self) -> dict[str, int]:
        rows = self._all("SELECT status, count(*) AS n FROM jobs "
                         "WHERE status IN ('queued', 'grading') GROUP BY status")
        counts = {"queued": 0, "grading": 0}
        counts.update({r["status"]: r["n"] for r in rows})
        return counts
