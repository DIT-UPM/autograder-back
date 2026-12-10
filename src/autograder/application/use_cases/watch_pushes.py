# SPDX-License-Identifier: AGPL-3.0-or-later
"""Push watching: queueing the students who pushed since the last round. Off by default."""
from __future__ import annotations

import logging

from ...domain.assignment import Assignment
from ..ports import AssignmentStore, ClassroomPlatform
from .enqueue_job import EnqueueJob
from .manage_assignments import not_configured

log = logging.getLogger(__name__)


class WatchPushes:
    def __init__(self, assignments: AssignmentStore, platform: ClassroomPlatform,
                 enqueue: EnqueueJob) -> None:
        self.assignments = assignments
        self.platform = platform
        self.enqueue = enqueue

    def set_watch(self, classroom: str, slug: str, enabled: bool, interval: int) -> Assignment:
        updated = self.assignments.set_watch(classroom, slug, enabled, interval)
        if updated is None:
            raise not_configured(classroom, slug)
        return updated

    def run_now(self, classroom: str, slug: str) -> int:
        """One round right now, even if watching is off."""
        assignment = self.assignments.get(classroom, slug)
        if assignment is None:
            raise not_configured(classroom, slug)
        return self.run(assignment)

    def run(self, assignment: Assignment) -> int:
        """Queues the students who pushed since the last round. Returns how many were queued."""
        seen = self.assignments.watch_state(assignment.classroom, assignment.slug)
        queued = 0
        for student in self.platform.student_repositories(assignment):
            if student.pushed_at and seen.get(student.repo) == student.pushed_at:
                continue
            # A submission already graded with the same tests ends quickly as "already graded".
            if self.enqueue.execute(assignment, student.user, source="watch"):
                queued += 1
            self.assignments.set_pushed(assignment.classroom, assignment.slug, student.repo,
                                        student.pushed_at)
        self.assignments.mark_watched(assignment.classroom, assignment.slug)
        return queued

    def run_due(self) -> None:
        """A round on every watched assignment whose interval has passed."""
        for assignment in self.assignments.due_for_watch():
            try:
                n = self.run(assignment)
                if n:
                    log.info("watch %s: %d new submission(s) queued", assignment.key, n)
            except Exception:
                log.exception("watch failure on %s; trying again next round", assignment.key)
                self.assignments.mark_watched(assignment.classroom, assignment.slug)
