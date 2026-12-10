# SPDX-License-Identifier: AGPL-3.0-or-later
"""The use cases, as the entry points (API, background workers) see them."""
from __future__ import annotations

from dataclasses import dataclass

from .use_cases.enqueue_job import EnqueueJob
from .use_cases.grade_submission import GradeSubmission
from .use_cases.list_students import ListStudents
from .use_cases.manage_assignments import ManageAssignments
from .use_cases.manage_hidden_tests import ManageHiddenTests
from .use_cases.process_next_job import ProcessNextJob
from .use_cases.query_jobs import QueryJobs
from .use_cases.recover_interrupted_work import RecoverInterruptedWork
from .use_cases.request_grading import RequestGrading
from .use_cases.save_scores import SaveScores
from .use_cases.service_health import ServiceHealth
from .use_cases.sync_assignments import SyncAssignments
from .use_cases.watch_pushes import WatchPushes


@dataclass(frozen=True)
class Services:
    assignments: ManageAssignments
    sync_assignments: SyncAssignments
    hidden_tests: ManageHiddenTests
    watch_pushes: WatchPushes
    list_students: ListStudents
    enqueue_job: EnqueueJob
    request_grading: RequestGrading
    grade_submission: GradeSubmission
    process_next_job: ProcessNextJob
    query_jobs: QueryJobs
    save_scores: SaveScores
    health: ServiceHealth
    recover: RecoverInterruptedWork
