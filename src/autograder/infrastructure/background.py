# SPDX-License-Identifier: AGPL-3.0-or-later
"""What runs in the background while the API waits for requests.

* **Workers** take queued jobs from the database and grade them, each in its own sandbox.
* **Score saver**: every `save_every` seconds writes the pending scores to the platform.
* **Watcher**: every `watch_tick` seconds checks which assignments with watching enabled are due
  (their own interval has passed) and queues the students who have pushed since the last round.

The queue lives in the database, so jobs survive a restart: jobs left half-way are queued again on
start-up, and pending scores are written on the next round.
"""
from __future__ import annotations

import logging
import threading

from ..application.services import Services

log = logging.getLogger(__name__)


class BackgroundService:
    def __init__(self, services: Services, workers: int, save_every: int,
                 watch_tick: int) -> None:
        self.services = services
        self.workers = workers
        self.save_every = save_every
        self.watch_tick = watch_tick
        self.stop_event = threading.Event()
        self.wake = threading.Event()   # set when a job is queued, so workers start at once
        self.threads: list[threading.Thread] = []
        services.enqueue_job.on_enqueued(self.wake.set)

    def _worker(self) -> None:
        while not self.stop_event.is_set():
            try:
                worked = self.services.process_next_job.execute()
            except Exception:
                log.exception("could not read the queue")
                self.stop_event.wait(5)
                continue
            if not worked:
                self.wake.wait(2)
                self.wake.clear()

    def _saver(self) -> None:
        scores = self.services.save_scores
        while not self.stop_event.wait(self.save_every):
            try:
                if scores.pending_count():
                    scores.execute()
            except Exception:
                log.exception("could not save the scores; will retry")

    def _watcher(self) -> None:
        while not self.stop_event.is_set():
            try:
                self.services.watch_pushes.run_due()
            except Exception:
                log.exception("could not read the watched assignments")
            self.stop_event.wait(self.watch_tick)

    def start(self) -> None:
        self.services.recover.execute()
        for i in range(self.workers):
            self.threads.append(threading.Thread(target=self._worker, name=f"worker-{i}",
                                                 daemon=True))
        self.threads.append(threading.Thread(target=self._saver, name="scores", daemon=True))
        self.threads.append(threading.Thread(target=self._watcher, name="watch", daemon=True))
        for t in self.threads:
            t.start()

    def stop(self, timeout: float = 30) -> None:
        """Stops the background threads and writes the pending scores."""
        self.stop_event.set()
        self.wake.set()
        for t in self.threads:
            t.join(timeout)
        try:
            if self.services.save_scores.pending_count():
                self.services.save_scores.execute()
        except Exception:
            log.exception("could not save the pending scores on shutdown; they stay pending")
