# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from typing import Any

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool


def create_pool(url: str, max_size: int = 10) -> ConnectionPool:
    return ConnectionPool(url, min_size=1, max_size=max_size, open=True,
                          kwargs={"row_factory": dict_row, "autocommit": True})


class PostgresStore:
    """Base of the stores: a shared connection pool."""

    def __init__(self, pool: ConnectionPool) -> None:
        self.pool = pool

    def ping(self) -> bool:
        try:
            with self.pool.connection(timeout=5) as conn:
                conn.execute("SELECT 1")
            return True
        except Exception:
            return False

    def _one(self, sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        with self.pool.connection() as conn:
            row: dict[str, Any] | None = conn.execute(sql, params).fetchone()  # type: ignore[arg-type,assignment]
        return row

    def _all(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self.pool.connection() as conn:
            rows: list[dict[str, Any]] = conn.execute(sql, params).fetchall()  # type: ignore[arg-type,assignment]
        return rows

    def _run(self, sql: str, params: tuple[Any, ...] = ()) -> int:
        with self.pool.connection() as conn:
            return conn.execute(sql, params).rowcount  # type: ignore[arg-type]
