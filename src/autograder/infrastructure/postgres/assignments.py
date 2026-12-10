# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from typing import Any

from psycopg.types.json import Jsonb

from ...application.ports import AssignmentStore
from ...domain.assignment import Assignment
from .connection import PostgresStore


def _assignment(row: dict[str, Any]) -> Assignment:
    return Assignment(**{k: row[k] for k in Assignment.__dataclass_fields__})


class PostgresAssignmentStore(PostgresStore, AssignmentStore):
    def list_all(self) -> list[Assignment]:
        return [_assignment(r) for r in
                self._all("SELECT * FROM assignments ORDER BY classroom, slug")]

    def get(self, classroom: str, slug: str) -> Assignment | None:
        row = self._one("SELECT * FROM assignments WHERE classroom = %s AND slug = %s",
                        (classroom, slug))
        return _assignment(row) if row else None

    def upsert(self, classroom: str, slug: str, template: str, ref: str, publish_release: bool,
               save_score: bool) -> Assignment:
        row = self._one(
            """INSERT INTO assignments (classroom, slug, template, ref, publish_release,
                                        save_score)
               VALUES (%s, %s, %s, %s, %s, %s)
               ON CONFLICT (classroom, slug) DO UPDATE SET
                   template = EXCLUDED.template, ref = EXCLUDED.ref,
                   publish_release = EXCLUDED.publish_release,
                   save_score = EXCLUDED.save_score, updated_at = now()
               RETURNING *""",
            (classroom, slug, template, ref, publish_release, save_score))
        assert row is not None
        return _assignment(row)

    def delete(self, classroom: str, slug: str) -> bool:
        return self._run("DELETE FROM assignments WHERE classroom = %s AND slug = %s",
                         (classroom, slug)) > 0

    def set_watch(self, classroom: str, slug: str, enabled: bool,
                  interval: int) -> Assignment | None:
        row = self._one(
            """UPDATE assignments SET watch_enabled = %s, watch_interval = %s,
                      last_watch_at = CASE WHEN %s THEN last_watch_at ELSE NULL END,
                      updated_at = now()
               WHERE classroom = %s AND slug = %s RETURNING *""",
            (enabled, interval, enabled, classroom, slug))
        return _assignment(row) if row else None

    def set_hidden_tests(self, classroom: str, slug: str,
                         tests: list[dict[str, Any]] | None) -> Assignment | None:
        row = self._one(
            """UPDATE assignments SET hidden_tests = %s, updated_at = now()
               WHERE classroom = %s AND slug = %s RETURNING *""",
            (Jsonb(tests) if tests is not None else None, classroom, slug))
        return _assignment(row) if row else None

    def due_for_watch(self) -> list[Assignment]:
        rows = self._all(
            """SELECT * FROM assignments WHERE watch_enabled AND (last_watch_at IS NULL
               OR last_watch_at + make_interval(secs => watch_interval) <= now())
               ORDER BY classroom, slug""")
        return [_assignment(r) for r in rows]

    def mark_watched(self, classroom: str, slug: str) -> None:
        self._run("UPDATE assignments SET last_watch_at = now() "
                  "WHERE classroom = %s AND slug = %s", (classroom, slug))

    def watch_state(self, classroom: str, slug: str) -> dict[str, str]:
        rows = self._all("SELECT repo, pushed_at FROM watch_state "
                         "WHERE classroom = %s AND slug = %s", (classroom, slug))
        return {r["repo"]: r["pushed_at"] for r in rows}

    def set_pushed(self, classroom: str, slug: str, repo: str, pushed_at: str) -> None:
        self._run(
            """INSERT INTO watch_state VALUES (%s, %s, %s, %s)
               ON CONFLICT (classroom, slug, repo) DO UPDATE SET pushed_at = EXCLUDED.pushed_at""",
            (classroom, slug, repo, pushed_at))
