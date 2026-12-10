# SPDX-License-Identifier: AGPL-3.0-or-later
"""Writing the pending scores to the classroom platform, one write per classroom.

Scores are kept in the database until their classroom's write succeeds, so none is lost if the
service stops or the platform fails. Each classroom is written with its organization's
credentials; one failing organization does not stop the others."""
from __future__ import annotations

import logging
import threading

from ...domain.score import PendingScore, SaveStatus
from ..errors import ExternalServiceError, OrganizationNotFound, ScoresNotSaved
from ..ports import Organizations, PendingScoreStore

log = logging.getLogger(__name__)

SavedKey = tuple[str, str, str, str]   # (organization, classroom, assignment, user)


class SaveScores:
    def __init__(self, pending: PendingScoreStore, organizations: Organizations) -> None:
        self.pending = pending
        self.organizations = organizations
        self._lock = threading.Lock()   # one writer at a time within this process

    def pending_count(self) -> int:
        return self.pending.count()

    def list_pending(self, organization: str | None = None) -> list[PendingScore]:
        return self.pending.list_all(organization)

    def execute(self) -> dict[SavedKey, SaveStatus]:
        """Writes what is pending. Returns {(organization, classroom, assignment, user): status}.
        """
        with self._lock:
            groups: dict[tuple[str, str], list[PendingScore]] = {}
            for row in self.pending.list_all():
                groups.setdefault((row.organization, row.classroom), []).append(row)
            statuses: dict[SavedKey, SaveStatus] = {}
            errors = []
            for (organization, classroom), items in groups.items():
                where = f"{organization}/{classroom}"
                try:
                    platform = self.organizations.platform(organization)
                    saved = platform.save_scores(classroom, items)
                except (ExternalServiceError, OrganizationNotFound) as exc:
                    errors.append(f"{where}: {exc.message}")
                    log.error("could not save the scores of %s: %s", where, exc.message)
                    continue
                statuses.update({(organization, *key): status for key, status in saved.items()})
                self.pending.delete([r.id for r in items])
        if statuses:
            log.info("scores saved: %d", len(statuses))
        for (organization, classroom, slug, user), status in statuses.items():
            if status == "kept":
                log.warning("%s/%s/%s %s: has a manual score from a teacher; not changed",
                            organization, classroom, slug, user)
        if errors:
            raise ScoresNotSaved("some scores could not be written and stay pending: "
                                 + "; ".join(errors), service="classroom platform", status=409)
        return statuses
