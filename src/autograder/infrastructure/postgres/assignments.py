# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from typing import Any

from psycopg.types.json import Jsonb

from ...application.ports import AssignmentStore
from ...domain.assignment import Assignment
from .connection import PostgresStore

KEY = "organization = %s AND classroom = %s AND slug = %s"


def _assignment(row: dict[str, Any]) -> Assignment:
    return Assignment(**{k: row[k] for k in Assignment.__dataclass_fields__})


class PostgresAssignmentStore(PostgresStore, AssignmentStore):
    def list_all(self, organization: str | None = None) -> list[Assignment]:
        if organization is None:
            rows = self._all("SELECT * FROM assignments ORDER BY organization, classroom, slug")
        else:
            rows = self._all("SELECT * FROM assignments WHERE organization = %s "
                             "ORDER BY classroom, slug", (organization,))
        return [_assignment(r) for r in rows]

    def get(self, organization: str, classroom: str, slug: str) -> Assignment | None:
        row = self._one(f"SELECT * FROM assignments WHERE {KEY}", (organization, classroom, slug))
        return _assignment(row) if row else None

    def upsert(self, organization: str, classroom: str, slug: str, template: str, ref: str,
               publish_release: bool, save_score: bool) -> Assignment:
        row = self._one(
            """INSERT INTO assignments (organization, classroom, slug, template, ref,
                                        publish_release, save_score)
               VALUES (%s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (organization, classroom, slug) DO UPDATE SET
                   template = EXCLUDED.template, ref = EXCLUDED.ref,
                   publish_release = EXCLUDED.publish_release,
                   save_score = EXCLUDED.save_score, updated_at = now()
               RETURNING *""",
            (organization, classroom, slug, template, ref, publish_release, save_score))
        assert row is not None
        return _assignment(row)

    def delete(self, organization: str, classroom: str, slug: str) -> bool:
        return self._run(f"DELETE FROM assignments WHERE {KEY}",
                         (organization, classroom, slug)) > 0

    def set_watch(self, organization: str, classroom: str, slug: str, enabled: bool,
                  interval: int) -> Assignment | None:
        row = self._one(
            f"""UPDATE assignments SET watch_enabled = %s, watch_interval = %s,
                       last_watch_at = CASE WHEN %s THEN last_watch_at ELSE NULL END,
                       updated_at = now()
                WHERE {KEY} RETURNING *""",
            (enabled, interval, enabled, organization, classroom, slug))
        return _assignment(row) if row else None

    def set_hidden_tests(self, organization: str, classroom: str, slug: str,
                         tests: list[dict[str, Any]] | None) -> Assignment | None:
        row = self._one(
            f"""UPDATE assignments SET hidden_tests = %s, updated_at = now()
                WHERE {KEY} RETURNING *""",
            (Jsonb(tests) if tests is not None else None, organization, classroom, slug))
        return _assignment(row) if row else None

    def due_for_watch(self) -> list[Assignment]:
        rows = self._all(
            """SELECT * FROM assignments WHERE watch_enabled AND (last_watch_at IS NULL
               OR last_watch_at + make_interval(secs => watch_interval) <= now())
               ORDER BY organization, classroom, slug""")
        return [_assignment(r) for r in rows]

    def mark_watched(self, organization: str, classroom: str, slug: str) -> None:
        self._run(f"UPDATE assignments SET last_watch_at = now() WHERE {KEY}",
                  (organization, classroom, slug))

    def watch_state(self, organization: str, classroom: str, slug: str) -> dict[str, str]:
        rows = self._all(f"SELECT repo, pushed_at FROM watch_state WHERE {KEY}",
                         (organization, classroom, slug))
        return {r["repo"]: r["pushed_at"] for r in rows}

    def set_pushed(self, organization: str, classroom: str, slug: str, repo: str,
                   pushed_at: str) -> None:
        self._run(
            """INSERT INTO watch_state VALUES (%s, %s, %s, %s, %s)
               ON CONFLICT (organization, classroom, slug, repo)
               DO UPDATE SET pushed_at = EXCLUDED.pushed_at""",
            (organization, classroom, slug, repo, pushed_at))
