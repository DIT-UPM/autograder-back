# SPDX-License-Identifier: AGPL-3.0-or-later
"""Presenters: domain objects and use case results → response DTOs. The API never returns
domain objects directly."""
from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime

from ..application.ports import OrganizationStatus
from ..application.use_cases.request_grading import GradingRequest
from ..application.use_cases.service_health import Health
from ..application.use_cases.sync_assignments import SyncItem
from ..domain.assignment import Assignment
from ..domain.audit import AuditEntry
from ..domain.job import Job
from ..domain.score import PendingScore, SaveStatus
from ..domain.session import Session
from ..domain.submission import StudentRepository
from .schemas import (
    AssignmentOut,
    AuditEntryOut,
    GradeResponse,
    HealthOut,
    JobOut,
    OrganizationOut,
    PendingScoreOut,
    SavedScoreOut,
    SessionOut,
    StudentOut,
    SyncItemOut,
    TestOut,
    WatchOut,
)


def _at(value: datetime | None) -> datetime:
    """A timestamp the store always sets."""
    assert value is not None
    return value


def assignment_out(a: Assignment, warnings: list[str] | None = None) -> AssignmentOut:
    return AssignmentOut(
        organization=a.organization, classroom=a.classroom, assignment=a.slug,
        template=a.template, ref=a.ref,
        publish_release=a.publish_release, save_score=a.save_score,
        hidden_tests=len(a.hidden_tests or []),
        watch=WatchOut(enabled=a.watch_enabled, interval_seconds=a.watch_interval,
                       last_round_at=a.last_watch_at),
        created_at=_at(a.created_at), updated_at=_at(a.updated_at), warnings=warnings or [])


def sync_item_out(item: SyncItem) -> SyncItemOut:
    return SyncItemOut(classroom=item.classroom, assignment=item.assignment,
                       action=item.action,  # type: ignore[arg-type]
                       reason=item.reason, template=item.template, warnings=item.warnings)


def student_out(s: StudentRepository) -> StudentOut:
    return StudentOut(user=s.user, repo=s.repo, pushed_at=s.pushed_at or None)


def grade_response(r: GradingRequest) -> GradeResponse:
    return GradeResponse(jobs=r.jobs, students=r.students, already_queued=r.already_queued)


def job_out(job: Job) -> JobOut:
    summary = job.summary or {}
    tests = summary.get("tests")
    return JobOut(
        id=job.id, organization=job.organization, classroom=job.classroom, assignment=job.slug,
        user=job.username,
        source=job.source,  # type: ignore[arg-type]
        status=job.status,  # type: ignore[arg-type]
        force=job.force, until=job.until,
        created_at=_at(job.created_at), started_at=job.started_at, finished_at=job.finished_at,
        outcome=job.outcome, commit=job.commit, points=job.points, max_points=job.max_points,
        late=job.late, release_url=job.release_url,
        tests=[TestOut(**t) for t in tests] if tests is not None else None, error=job.error)


def pending_score_out(r: PendingScore) -> PendingScoreOut:
    return PendingScoreOut(organization=r.organization, classroom=r.classroom,
                           assignment=r.slug, user=r.owner, score=r.record["score"],
                           max_score=r.record["max-score"],
                           graded_at=r.record["graded_at"], queued_at=_at(r.created_at))


def saved_scores_out(statuses: Mapping[tuple[str, str, str, str], SaveStatus]
                     ) -> list[SavedScoreOut]:
    return [SavedScoreOut(organization=o, classroom=c, assignment=a, user=u, result=r)
            for (o, c, a, u), r in statuses.items()]


def health_out(h: Health) -> HealthOut:
    return HealthOut(status=h.status,  # type: ignore[arg-type]
                     database=h.database, sandbox_image=h.sandbox,
                     organizations=h.organizations,
                     organizations_failing=h.organizations_failing, queued=h.queued,
                     grading=h.grading, pending_scores=h.pending_scores,
                     watched_assignments=h.watched_assignments)


def organization_out(status: OrganizationStatus) -> OrganizationOut:
    return OrganizationOut(name=status.name, reachable=status.ok, error=status.error)


def session_out(session: Session) -> SessionOut:
    return SessionOut(expires_at=session.expires_at)


def audit_entry_out(entry: AuditEntry) -> AuditEntryOut:
    return AuditEntryOut(at=_at(entry.at),
                         action=entry.action,  # type: ignore[arg-type]
                         organization=entry.organization, classroom=entry.classroom,
                         assignment=entry.slug, details=entry.details)
