# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from typing import Any

from psycopg.types.json import Jsonb

from ...application.ports import PendingScoreStore
from ...domain.score import PendingScore
from .connection import PostgresStore


class PostgresPendingScoreStore(PostgresStore, PendingScoreStore):
    def add(self, organization: str, classroom: str, slug: str, assignment_type: str,
            record: dict[str, Any], force: bool = False) -> None:
        self._run(
            """INSERT INTO pending_scores (organization, classroom, slug, owner,
                                           assignment_type, record, force)
               VALUES (%s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (organization, classroom, slug, lower(owner)) DO UPDATE SET
                   id = nextval('pending_scores_id_seq'),
                   assignment_type = EXCLUDED.assignment_type, record = EXCLUDED.record,
                   force = EXCLUDED.force, created_at = now()""",
            (organization, classroom, slug, record["owner"], assignment_type, Jsonb(record),
             force))

    def list_all(self, organization: str | None = None) -> list[PendingScore]:
        if organization is None:
            rows = self._all("SELECT * FROM pending_scores ORDER BY organization, classroom, id")
        else:
            rows = self._all("SELECT * FROM pending_scores WHERE organization = %s "
                             "ORDER BY classroom, id", (organization,))
        return [PendingScore(**r) for r in rows]

    def delete(self, ids: list[int]) -> None:
        if ids:
            self._run("DELETE FROM pending_scores WHERE id = ANY(%s)", (list(ids),))

    def count(self) -> int:
        row = self._one("SELECT count(*) AS n FROM pending_scores")
        return int(row["n"]) if row else 0
