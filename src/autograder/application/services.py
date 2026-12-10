# SPDX-License-Identifier: AGPL-3.0-or-later
"""The use cases, as the entry points (API, background workers) see them."""
from __future__ import annotations

from dataclasses import dataclass

from .ports import (
    AssignmentStore,
    ClassroomPlatform,
    Clock,
    CodeHost,
    GradedCommitStore,
    JobStore,
    LanguagePlugin,
    PendingScoreStore,
    Sandbox,
    Workspace,
)
from .use_cases.check_assignment import CheckAssignment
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


def build_services(*, platform: ClassroomPlatform, code_host: CodeHost, workspace: Workspace,
                   sandbox: Sandbox, plugin: LanguagePlugin, assignments: AssignmentStore,
                   jobs: JobStore, pending_scores: PendingScoreStore,
                   graded: GradedCommitStore, clock: Clock) -> Services:
    """Wires the use cases to the ports. The composition root gives it the adapters; the unit
    tests give it fakes."""
    check = CheckAssignment(platform, workspace, plugin)
    enqueue = EnqueueJob(jobs)
    grade = GradeSubmission(platform, code_host, workspace, sandbox, plugin, pending_scores,
                            graded, clock)
    return Services(
        assignments=ManageAssignments(assignments, check),
        sync_assignments=SyncAssignments(platform, assignments, check),
        hidden_tests=ManageHiddenTests(assignments, workspace, plugin),
        watch_pushes=WatchPushes(assignments, platform, enqueue),
        list_students=ListStudents(assignments, platform),
        enqueue_job=enqueue,
        request_grading=RequestGrading(assignments, platform, enqueue),
        grade_submission=grade,
        process_next_job=ProcessNextJob(jobs, assignments, grade),
        query_jobs=QueryJobs(jobs),
        save_scores=SaveScores(pending_scores, platform),
        health=ServiceHealth(assignments, jobs, pending_scores, sandbox),
        recover=RecoverInterruptedWork(jobs, sandbox),
    )
