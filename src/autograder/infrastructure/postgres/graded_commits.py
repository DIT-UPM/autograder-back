# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from ...application.ports import GradedCommitStore
from ...domain.score import GradedCommit
from .connection import PostgresStore


class PostgresGradedCommitStore(PostgresStore, GradedCommitStore):
    def find(self, repo: str, sha: str, fingerprint: str) -> GradedCommit | None:
        row = self._one("SELECT * FROM graded_commits WHERE repo = %s AND sha = %s "
                        "AND fingerprint = %s", (repo, sha, fingerprint))
        return GradedCommit(**row) if row else None

    def add(self, graded: GradedCommit) -> None:
        self._run(
            """INSERT INTO graded_commits (repo, sha, fingerprint, classroom, slug, username,
                                           points, max_points, release_url)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON CONFLICT (repo, sha, fingerprint) DO UPDATE SET
                   classroom = EXCLUDED.classroom, slug = EXCLUDED.slug,
                   username = EXCLUDED.username, points = EXCLUDED.points,
                   max_points = EXCLUDED.max_points, release_url = EXCLUDED.release_url,
                   graded_at = now()""",
            (graded.repo, graded.sha, graded.fingerprint, graded.classroom, graded.slug,
             graded.username, graded.points, graded.max_points, graded.release_url))
