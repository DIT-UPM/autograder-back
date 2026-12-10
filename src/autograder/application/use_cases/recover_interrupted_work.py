# SPDX-License-Identifier: AGPL-3.0-or-later
"""On start-up: removing the sandboxes and re-queueing the jobs a stop left half-way."""
from __future__ import annotations

import logging

from ..ports import JobStore, Sandbox

log = logging.getLogger(__name__)


class RecoverInterruptedWork:
    def __init__(self, jobs: JobStore, sandbox: Sandbox) -> None:
        self.jobs = jobs
        self.sandbox = sandbox

    def execute(self) -> None:
        removed = self.sandbox.remove_leftovers()
        if removed:
            log.info("removed %d sandbox container(s) left by the last stop", removed)
        requeued = self.jobs.requeue_interrupted()
        if requeued:
            log.info("%d job(s) interrupted by the last stop queued again", requeued)
