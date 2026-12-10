# SPDX-License-Identifier: AGPL-3.0-or-later
"""Writing the pending scores to the classroom platform, one write per classroom.

Scores are kept in the database until their classroom's write succeeds, so none is lost if the
service stops or the platform fails."""
from __future__ import annotations

import logging
import threading

from ...domain.score import PendingScore, SaveStatus
from ..errors import ExternalServiceError, ScoresNotSaved
from ..ports import ClassroomPlatform, PendingScoreStore

log = logging.getLogger(__name__)


class SaveScores:
    def __init__(self, pending: PendingScoreStore, platform: ClassroomPlatform) -> None:
        self.pending = pending
        self.platform = platform
        self._lock = threading.Lock()   # one writer at a time within this process

    def pending_count(self) -> int:
        return self.pending.count()

    def list_pending(self) -> list[PendingScore]:
        return self.pending.list_all()

    def execute(self) -> dict[tuple[str, str, str], SaveStatus]:
        """Writes what is pending. Returns {(classroom, assignment, user): status}."""
        with self._lock:
            by_classroom: dict[str, list[PendingScore]] = {}
            for row in self.pending.list_all():
                by_classroom.setdefault(row.classroom, []).append(row)
            statuses: dict[tuple[str, str, str], SaveStatus] = {}
            errors = []
            for classroom, items in by_classroom.items():
                try:
                    statuses.update(self.platform.save_scores(classroom, items))
                except ExternalServiceError as exc:
                    errors.append(f"{classroom}: {exc}")
                    log.error("could not save the scores of %s: %s", classroom, exc)
                else:
                    self.pending.delete([r.id for r in items])
        if statuses:
            log.info("scores saved to %s: %d", self.platform.name, len(statuses))
        for (classroom, slug, user), status in statuses.items():
            if status == "kept":
                log.warning("%s/%s %s: has a manual score from a teacher; not changed",
                            classroom, slug, user)
        if errors:
            raise ScoresNotSaved("some scores could not be written and stay pending: "
                                 + "; ".join(errors), service=self.platform.name, status=409)
        return statuses
