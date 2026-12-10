# SPDX-License-Identifier: AGPL-3.0-or-later
"""In-memory fakes of every port, for the use case unit tests. No network, no database, no
Docker, no files beyond pytest's tmp_path."""
from __future__ import annotations

import itertools
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from autograder.application.errors import (
    ClassroomNotFound,
    ExternalServiceError,
    InvalidTests,
    SandboxError,
)
from autograder.application.ports import (
    AssignmentStore,
    ClassroomPlatform,
    Clock,
    CodeHost,
    GradedCommitStore,
    JobStore,
    LanguagePlugin,
    PendingScoreStore,
    PublishedResult,
    Sandbox,
    SandboxSession,
    Workspace,
)
from autograder.domain.assignment import Assignment, DeclaredAssignment, TemplateRef
from autograder.domain.grading import Execution, GradingResult, TestOutcome, TestSpec
from autograder.domain.job import Job
from autograder.domain.score import GradedCommit, GradingReport, PendingScore, SaveStatus
from autograder.domain.submission import (
    Commit,
    PreparedSubmission,
    StudentRepository,
    Submission,
    Template,
)

NOW = datetime(2026, 11, 10, 12, 0, tzinfo=UTC)


class FixedClock(Clock):
    def __init__(self, now: datetime = NOW) -> None:
        self.current = now

    def now(self) -> datetime:
        return self.current

    def advance(self, seconds: float) -> None:
        self.current += timedelta(seconds=seconds)


# ─── Stores ──────────────────────────────────────────────────────────────────

class MemoryAssignments(AssignmentStore):
    def __init__(self, clock: Clock | None = None) -> None:
        self.clock = clock or FixedClock()
        self.items: dict[tuple[str, str], Assignment] = {}
        self.pushes: dict[tuple[str, str], dict[str, str]] = {}
        self.available = True

    def ping(self) -> bool:
        return self.available

    def add(self, assignment: Assignment) -> Assignment:
        stamped = replace(assignment, created_at=assignment.created_at or self.clock.now(),
                          updated_at=assignment.updated_at or self.clock.now())
        self.items[(assignment.classroom, assignment.slug)] = stamped
        return stamped

    def list_all(self) -> list[Assignment]:
        return [self.items[k] for k in sorted(self.items)]

    def get(self, classroom: str, slug: str) -> Assignment | None:
        return self.items.get((classroom, slug))

    def upsert(self, classroom: str, slug: str, template: str, ref: str, publish_release: bool,
               save_score: bool) -> Assignment:
        current = self.items.get((classroom, slug)) or Assignment(classroom, slug, template,
                                                                  created_at=self.clock.now())
        updated = replace(current, template=template, ref=ref, publish_release=publish_release,
                          save_score=save_score, updated_at=self.clock.now())
        self.items[(classroom, slug)] = updated
        return updated

    def delete(self, classroom: str, slug: str) -> bool:
        self.pushes.pop((classroom, slug), None)
        return self.items.pop((classroom, slug), None) is not None

    def _update(self, classroom: str, slug: str, **changes: Any) -> Assignment | None:
        current = self.items.get((classroom, slug))
        if current is None:
            return None
        self.items[(classroom, slug)] = replace(current, **changes)
        return self.items[(classroom, slug)]

    def set_watch(self, classroom: str, slug: str, enabled: bool,
                  interval: int) -> Assignment | None:
        current = self.items.get((classroom, slug))
        last = current.last_watch_at if current and enabled else None
        return self._update(classroom, slug, watch_enabled=enabled, watch_interval=interval,
                            last_watch_at=last)

    def set_hidden_tests(self, classroom: str, slug: str,
                         tests: list[dict[str, Any]] | None) -> Assignment | None:
        return self._update(classroom, slug, hidden_tests=tests)

    def due_for_watch(self) -> list[Assignment]:
        now = self.clock.now()
        return [a for a in self.list_all() if a.watch_enabled and (
            a.last_watch_at is None
            or a.last_watch_at + timedelta(seconds=a.watch_interval) <= now)]

    def mark_watched(self, classroom: str, slug: str) -> None:
        self._update(classroom, slug, last_watch_at=self.clock.now())

    def watch_state(self, classroom: str, slug: str) -> dict[str, str]:
        return dict(self.pushes.get((classroom, slug), {}))

    def set_pushed(self, classroom: str, slug: str, repo: str, pushed_at: str) -> None:
        self.pushes.setdefault((classroom, slug), {})[repo] = pushed_at


class MemoryJobs(JobStore):
    def __init__(self) -> None:
        self.items: dict[str, Job] = {}
        self._ids = itertools.count(1)

    def ping(self) -> bool:
        return True

    def enqueue(self, classroom: str, slug: str, username: str, force: bool = False,
                until: str | None = None, source: str = "api") -> str | None:
        if any(j.status == "queued" and (j.classroom, j.slug, j.username.lower())
               == (classroom, slug, username.lower()) for j in self.items.values()):
            return None
        ident = f"job-{next(self._ids)}"
        self.items[ident] = Job(id=ident, classroom=classroom, slug=slug, username=username,
                                source=source, status="queued", force=force, until=until,
                                created_at=NOW)
        return ident

    def claim(self) -> Job | None:
        for job in self.items.values():
            if job.status == "queued":
                job.status = "grading"
                return replace(job)
        return None

    def finish(self, ident: str, summary: dict[str, Any]) -> None:
        job = self.items[ident]
        job.status, job.summary, job.outcome = "done", summary, summary.get("status")
        job.points, job.max_points = summary.get("points"), summary.get("max_points")

    def fail(self, ident: str, error: str) -> None:
        self.items[ident].status, self.items[ident].error = "error", error

    def requeue_interrupted(self) -> int:
        grading = [j for j in self.items.values() if j.status == "grading"]
        for job in grading:
            job.status = "queued"
        return len(grading)

    def get(self, ident: str) -> Job | None:
        return self.items.get(ident)

    def find(self, classroom: str | None = None, slug: str | None = None,
             username: str | None = None, status: str | None = None,
             limit: int = 100) -> list[Job]:
        found = [j for j in reversed(self.items.values())
                 if (classroom is None or j.classroom == classroom)
                 and (slug is None or j.slug == slug)
                 and (username is None or j.username.lower() == username.lower())
                 and (status is None or j.status == status)]
        return found[:limit]

    def counts(self) -> dict[str, int]:
        return {s: sum(j.status == s for j in self.items.values()) for s in ("queued", "grading")}


class MemoryGradedCommits(GradedCommitStore):
    def __init__(self) -> None:
        self.items: dict[tuple[str, str, str], GradedCommit] = {}

    def ping(self) -> bool:
        return True

    def find(self, repo: str, sha: str, fingerprint: str) -> GradedCommit | None:
        return self.items.get((repo, sha, fingerprint))

    def add(self, graded: GradedCommit) -> None:
        self.items[(graded.repo, graded.sha, graded.fingerprint)] = graded


class MemoryPendingScores(PendingScoreStore):
    def __init__(self) -> None:
        self.items: dict[tuple[str, str, str], PendingScore] = {}
        self._ids = itertools.count(1)

    def ping(self) -> bool:
        return True

    def add(self, classroom: str, slug: str, assignment_type: str, record: dict[str, Any],
            force: bool = False) -> None:
        key = (classroom, slug, record["owner"].lower())
        self.items[key] = PendingScore(id=next(self._ids), classroom=classroom, slug=slug,
                                       owner=record["owner"], assignment_type=assignment_type,
                                       record=record, force=force, created_at=NOW)

    def list_all(self) -> list[PendingScore]:
        return sorted(self.items.values(), key=lambda s: (s.classroom, s.id))

    def delete(self, ids: list[int]) -> None:
        self.items = {k: v for k, v in self.items.items() if v.id not in ids}

    def count(self) -> int:
        return len(self.items)


# ─── Platform and code host ──────────────────────────────────────────────────

def declared(slug: str, classroom: str = "room", template: str | None = "org/template",
             **changes: Any) -> DeclaredAssignment:
    base = DeclaredAssignment(
        classroom=classroom, slug=slug, uses_platform_autograder=False, grading_mode="manual",
        template=TemplateRef(template, "main") if template else None)
    return replace(base, **changes)


class FakePlatform(ClassroomPlatform):
    name = "Fake platform"

    def __init__(self) -> None:
        self.classrooms: dict[str, list[DeclaredAssignment]] = {}
        self.students: dict[tuple[str, str], list[StudentRepository]] = {}
        self.saved: list[tuple[str, list[PendingScore]]] = []
        self.kept: set[str] = set()              # users with a teacher's manual score
        self.failing: set[str] = set()           # classrooms whose save fails

    def declare(self, *assignments: DeclaredAssignment) -> None:
        for a in assignments:
            self.classrooms.setdefault(a.classroom, []).append(a)

    def list_classrooms(self) -> list[str]:
        return sorted(self.classrooms)

    def declared_assignments(self, classroom: str) -> list[DeclaredAssignment]:
        if classroom not in self.classrooms:
            raise ClassroomNotFound("Not Found", classroom=classroom)
        return list(self.classrooms[classroom])

    def student_repository(self, assignment: Assignment, user: str) -> str:
        return f"{assignment.classroom}-{assignment.slug}-{user}"

    def student_repositories(self, assignment: Assignment) -> list[StudentRepository]:
        return list(self.students.get((assignment.classroom, assignment.slug), []))

    def result_record(self, report: GradingReport) -> dict[str, Any]:
        return {"owner": report.owner, "score": report.points, "max-score": report.max_points,
                "graded_at": report.graded_at, "release": report.release_url or report.commit_url,
                "tests": [{"name": t.name, "passed": t.passed,
                           "detail": "hidden" if t.name in report.hidden else t.reason}
                          for t in report.tests]}

    def save_scores(self, classroom: str,
                    scores: list[PendingScore]) -> dict[tuple[str, str, str], SaveStatus]:
        if classroom in self.failing:
            raise ExternalServiceError("conflict", service="fake", status=409)
        self.saved.append((classroom, scores))
        return {(classroom, s.slug, s.owner.lower()):
                ("kept" if s.owner in self.kept and not s.force else "new") for s in scores}


class FakeCodeHost(CodeHost):
    def __init__(self) -> None:
        self.commits: dict[str, Commit] = {}
        self.published: list[dict[str, Any]] = []
        self.attachments: dict[str, dict[str, bytes]] = {}

    def push(self, repo: str, sha: str = "a" * 40, date: str = "2026-11-03T18:00:00Z") -> Commit:
        commit = Commit(owner="org", repo=repo, sha=sha, date=date, branch="main",
                        url=f"https://host/org/{repo}/commit/{sha}",
                        review_url=f"https://host/org/{repo}/compare/feedback...{sha}")
        self.commits[repo] = commit
        return commit

    def latest_commit(self, repo: str, until: str | None = None) -> Commit:
        if repo not in self.commits:
            raise ExternalServiceError(f"{repo} not found", service="fake", status=404)
        return self.commits[repo]

    def resolve(self, repo: str, ref: str) -> str:
        return "t" * 40

    def download(self, repo: str, sha: str, dest: Path, max_bytes: int | None = None) -> None:
        dest.mkdir(parents=True, exist_ok=True)

    def publish_result(self, submission: Submission, title: str, body: str,
                       stamp: str) -> PublishedResult:
        url = f"https://host/org/{submission.repo}/releases/{len(self.published) + 1}"
        self.published.append({"repo": submission.repo, "title": title, "body": body,
                               "stamp": stamp, "url": url})
        return PublishedResult(url=url, handle=url)

    def attach(self, published: PublishedResult, name: str, data: bytes) -> None:
        self.attachments.setdefault(published.url, {})[name] = data


# ─── Workspace, sandbox and language ─────────────────────────────────────────

class FakeWorkspace(Workspace):
    def __init__(self, root: Path, restored: list[str] | None = None) -> None:
        self.root = root
        self.restored = restored or []
        self.fingerprint = "visible-fp"
        self.error: Exception | None = None
        self.prepared: list[Path] = []
        self.removed: list[Path] = []

    def template(self, assignment: Assignment) -> Template:
        if self.error:
            raise self.error
        return Template(repo=assignment.template, sha="t" * 40, dir=self.root / "template",
                        settings={"tests": "tests.json"})

    def tests_fingerprint(self, template: Template, grader_dir: str) -> str:
        return self.fingerprint

    @contextmanager
    def prepare(self, submission: Submission, template: Template, grader_dir: str,
                grader_files: dict[str, bytes]) -> Iterator[PreparedSubmission]:
        folder = self.root / f"{submission.repo}-{submission.sha7}"
        folder.mkdir(parents=True, exist_ok=True)
        self.prepared.append(folder)
        try:
            yield PreparedSubmission(folder=folder, restored=list(self.restored))
        finally:
            self.removed.append(folder)


@dataclass
class FakeSession(SandboxSession):
    folder: Path
    commands: list[str] = field(default_factory=list)

    def run(self, command: str, stdin: str | None, timeout: int) -> Execution:
        self.commands.append(command)
        return Execution(0, "")


class FakeSandbox(Sandbox):
    def __init__(self) -> None:
        self.sessions: list[FakeSession] = []
        self.closed: list[FakeSession] = []
        self.leftovers = 0
        self.is_ready: bool | None = True
        self.fail = False

    @contextmanager
    def open(self, folder: Path, grader_dir: str) -> Iterator[SandboxSession]:
        if self.fail:
            raise SandboxError("no sandbox")
        session = FakeSession(folder)
        self.sessions.append(session)
        try:
            yield session
        finally:
            self.closed.append(session)

    def remove_leftovers(self) -> int:
        removed, self.leftovers = self.leftovers, 0
        return removed

    def ready(self) -> bool | None:
        return self.is_ready


def spec(name: str, points: int = 1, type: str = "io", **changes: Any) -> TestSpec:
    return TestSpec(name=name, type=type, run=f"python {name}.py", points=points, **changes)


class FakePlugin(LanguagePlugin):
    """Visible tests are set by the test; a test passes unless its name is in `failing`."""
    name = "fake"
    engine_version = "9.9.9"

    def __init__(self, visible: list[TestSpec] | None = None) -> None:
        self.visible = visible if visible is not None else [spec("visible 1"), spec("visible 2")]
        self.failing: set[str] = set()
        self.outputs: dict[str, str] = {}
        self.ran: list[list[TestSpec]] = []

    def load_tests(self, root: Path, grader_dir: str, settings: dict[str, Any]) -> list[TestSpec]:
        return list(self.visible)

    def parse_tests(self, raw: list[dict[str, Any]], hidden: bool = False) -> list[TestSpec]:
        tests = []
        for t in raw:
            if not t.get("name") or not t.get("run"):
                raise InvalidTests("a test has no name or no run")
            tests.append(TestSpec(name=t["name"], type=t.get("type", "io"), run=t["run"],
                                  points=int(t.get("points", 0)), input=t.get("input", ""),
                                  expected=t.get("expected", "")))
        return tests

    def warnings(self, visible: list[TestSpec], hidden: list[TestSpec]) -> list[str]:
        return [f"{t.name} is risky" for t in visible if t.type == "python"]

    def grader_files(self) -> dict[str, bytes]:
        return {"harness": b"fake"}

    def run_tests(self, tests: list[TestSpec], folder: Path, session: SandboxSession,
                  grader_dir: str) -> GradingResult:
        self.ran.append(list(tests))
        for t in tests:
            session.run(t.run, t.input, t.timeout)
        outcomes = []
        for t in tests:
            passed = t.name not in self.failing
            outcomes.append(TestOutcome(
                name=t.name, type=t.type, passed=passed, points=t.points if passed else 0,
                max_points=t.points, reason="" if passed else "the output differs",
                input=t.input, expected=t.expected, output=self.outputs.get(t.name, "out"),
                comparison="included"))
        return GradingResult(tests=outcomes)
