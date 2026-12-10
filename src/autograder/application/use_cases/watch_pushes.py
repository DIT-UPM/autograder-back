# SPDX-License-Identifier: AGPL-3.0-or-later
"""Push watching: queueing the students who pushed since the last round. Off by default."""
from __future__ import annotations

import logging

from ...domain.assignment import Assignment
from ..ports import AssignmentStore, Organizations
from .enqueue_job import EnqueueJob
from .manage_assignments import not_configured

log = logging.getLogger(__name__)


class WatchPushes:
    def __init__(self, assignments: AssignmentStore, organizations: Organizations,
                 enqueue: EnqueueJob) -> None:
        self.assignments = assignments
        self.organizations = organizations
        self.enqueue = enqueue

    def set_watch(self, organization: str, classroom: str, slug: str, enabled: bool,
                  interval: int) -> Assignment:
        updated = self.assignments.set_watch(organization, classroom, slug, enabled, interval)
        if updated is None:
            raise not_configured(organization, classroom, slug)
        return updated

    def run_now(self, organization: str, classroom: str, slug: str) -> int:
        """One round right now, even if watching is off."""
        assignment = self.assignments.get(organization, classroom, slug)
        if assignment is None:
            raise not_configured(organization, classroom, slug)
        return self.run(assignment)

    def run(self, assignment: Assignment) -> int:
        """Queues the students who pushed since the last round. Returns how many were queued."""
        a = assignment
        seen = self.assignments.watch_state(a.organization, a.classroom, a.slug)
        platform = self.organizations.platform(a.organization)
        queued = 0
        for student in platform.student_repositories(a):
            if student.pushed_at and seen.get(student.repo) == student.pushed_at:
                continue
            # A submission already graded with the same tests ends quickly as "already graded".
            if self.enqueue.execute(a, student.user, source="watch"):
                queued += 1
            self.assignments.set_pushed(a.organization, a.classroom, a.slug, student.repo,
                                        student.pushed_at)
        self.assignments.mark_watched(a.organization, a.classroom, a.slug)
        return queued

    def run_due(self) -> None:
        """A round on every watched assignment whose interval has passed. A failure (an
        organization whose token expired, say) affects only that assignment."""
        for assignment in self.assignments.due_for_watch():
            try:
                n = self.run(assignment)
                if n:
                    log.info("watch %s: %d new submission(s) queued", assignment.key, n)
            except Exception:
                log.exception("watch failure on %s; trying again next round", assignment.key)
                self.assignments.mark_watched(assignment.organization, assignment.classroom,
                                              assignment.slug)
