# SPDX-License-Identifier: AGPL-3.0-or-later
"""The use cases, as the entry points (API, background workers) see them."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from .ports import (
    AssignmentStore,
    AuditLog,
    Clock,
    GradedCommitStore,
    JobStore,
    LanguagePlugin,
    Organizations,
    PendingScoreStore,
    Sandbox,
    SessionStore,
    Workspace,
)
from .use_cases.check_assignment import CheckAssignment
from .use_cases.enqueue_job import EnqueueJob
from .use_cases.grade_submission import GradeSubmission
from .use_cases.list_organizations import ListOrganizations
from .use_cases.list_students import ListStudents
from .use_cases.manage_assignments import ManageAssignments
from .use_cases.manage_hidden_tests import ManageHiddenTests
from .use_cases.manage_sessions import ManageSessions
from .use_cases.process_next_job import ProcessNextJob
from .use_cases.query_audit import QueryAudit
from .use_cases.query_jobs import QueryJobs
from .use_cases.recover_interrupted_work import RecoverInterruptedWork
from .use_cases.request_grading import RequestGrading
from .use_cases.save_scores import SaveScores
from .use_cases.service_health import ServiceHealth
from .use_cases.sync_assignments import SyncAssignments
from .use_cases.watch_pushes import WatchPushes


@dataclass(frozen=True)
class Services:
    organizations: ListOrganizations
    sessions: ManageSessions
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
    audit: QueryAudit
    health: ServiceHealth
    recover: RecoverInterruptedWork


def build_services(*, organizations: Organizations, workspace: Workspace, sandbox: Sandbox,
                   plugin: LanguagePlugin, assignments: AssignmentStore, jobs: JobStore,
                   pending_scores: PendingScoreStore, graded: GradedCommitStore,
                   sessions: SessionStore, audit: AuditLog, clock: Clock,
                   admin_secret: str, session_ttl: timedelta = timedelta(hours=12)
                   ) -> Services:
    """Wires the use cases to the ports. The composition root gives it the adapters; the unit
    tests give it fakes."""
    check = CheckAssignment(organizations, workspace, plugin)
    enqueue = EnqueueJob(jobs)
    grade = GradeSubmission(organizations, workspace, sandbox, plugin, pending_scores, graded,
                            clock)
    return Services(
        organizations=ListOrganizations(organizations),
        sessions=ManageSessions(admin_secret, sessions, clock, ttl=session_ttl),
        assignments=ManageAssignments(assignments, check, audit),
        sync_assignments=SyncAssignments(organizations, assignments, check, audit),
        hidden_tests=ManageHiddenTests(assignments, workspace, plugin, audit),
        watch_pushes=WatchPushes(assignments, organizations, enqueue),
        list_students=ListStudents(assignments, organizations),
        enqueue_job=enqueue,
        request_grading=RequestGrading(assignments, organizations, enqueue, audit),
        grade_submission=grade,
        process_next_job=ProcessNextJob(jobs, assignments, grade),
        query_jobs=QueryJobs(jobs),
        save_scores=SaveScores(pending_scores, organizations),
        audit=QueryAudit(audit),
        health=ServiceHealth(assignments, jobs, pending_scores, sandbox, organizations),
        recover=RecoverInterruptedWork(jobs, sandbox),
    )
