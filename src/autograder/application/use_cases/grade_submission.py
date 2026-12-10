# SPDX-License-Identifier: AGPL-3.0-or-later
"""One grading run from start to finish: submission → prepared folder → tests in the sandbox →
result published for the student → score pending to be saved in the classroom platform."""
from __future__ import annotations

import hashlib
import json
import logging
from typing import Any

from ...domain.assignment import Assignment
from ...domain.grading import GradingResult, TestSpec, is_late
from ...domain.score import GradedCommit, GradingReport
from ...domain.submission import Submission
from ...version import VERSION
from .. import messages
from ..errors import GradingError
from ..ports import (
    Clock,
    GradedCommitStore,
    LanguagePlugin,
    Organizations,
    PendingScoreStore,
    Sandbox,
    Workspace,
)

log = logging.getLogger(__name__)

RESULT_FILE = "result.json"


def tests_fingerprint(base: str, hidden: list[dict[str, Any]] | None) -> str:
    """Changes when the visible or the hidden tests change, so that graded submissions are graded
    again with the new tests."""
    if not hidden:
        return base
    text = json.dumps(hidden, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256((base + text).encode()).hexdigest()[:16]


class GradeSubmission:
    def __init__(self, organizations: Organizations, workspace: Workspace, sandbox: Sandbox,
                 plugin: LanguagePlugin, scores: PendingScoreStore, graded: GradedCommitStore,
                 clock: Clock, version: str = VERSION) -> None:
        self.organizations = organizations
        self.workspace = workspace
        self.sandbox = sandbox
        self.plugin = plugin
        self.scores = scores
        self.graded = graded
        self.clock = clock
        self.version = version

    def hidden_tests(self, assignment: Assignment) -> list[TestSpec]:
        if not assignment.hidden_tests:
            return []
        return self.plugin.parse_tests(assignment.hidden_tests, hidden=True)

    def execute(self, assignment: Assignment, user: str, until: str | None = None,
                force: bool = False, publish_result: bool = True) -> dict[str, Any]:
        """Grades a student's submission. Returns a summary (stored with the job).

        Everything is read and written with the credentials of the assignment's organization."""
        platform = self.organizations.platform(assignment.organization)
        code_host = self.organizations.code_host(assignment.organization)
        declared = platform.declared_assignment(assignment.classroom, assignment.slug)
        if not declared.individual:
            raise GradingError(f"{assignment.key} is a {declared.mode} assignment: for now the "
                               "grader only grades individual assignments",
                               assignment=assignment.key, mode=declared.mode)
        if declared.uses_platform_autograder:
            log.warning("%s does not have \"Do not use the built-in autograder\": every push will "
                        "spend Actions minutes on the Classroom 50 autograder", assignment.key)

        repo = platform.student_repository(assignment, user)
        submission = Submission(classroom=assignment.classroom, assignment=assignment.slug,
                                user=user, commit=code_host.latest_commit(repo, until))
        template = self.workspace.template(assignment)
        fingerprint = tests_fingerprint(
            self.workspace.tests_fingerprint(template, assignment.grader_dir),
            assignment.hidden_tests)
        summary: dict[str, Any] = {
            "organization": assignment.organization, "classroom": assignment.classroom,
            "assignment": assignment.slug, "user": user,
            "repo": submission.repo, "commit": submission.sha7, "date": submission.date,
            "date_source": submission.commit.date_source}

        repo = f"{submission.commit.owner}/{submission.repo}"
        if publish_result and not force:
            previous = self.graded.find(repo, submission.sha, fingerprint)
            if previous:
                return {**summary, "status": "already graded", "points": previous.points,
                        "max_points": previous.max_points, "release": previous.release_url}

        hidden = self.hidden_tests(assignment)
        with self.workspace.prepare(submission, template, assignment.grader_dir,
                                    self.plugin.grader_files()) as prepared:
            tests = self.plugin.load_tests(prepared.folder, assignment.grader_dir,
                                           template.settings)
            repeated = sorted({t.name for t in tests} & {t.name for t in hidden})
            if repeated:
                raise GradingError(f"hidden tests with the same name as visible ones: {repeated}",
                                   names=repeated)
            log.info("grading %s@%s (%d visible and %d hidden tests)", submission.repo,
                     submission.sha7, len(tests), len(hidden))
            # Hidden tests run in a sandbox of their own, on a pristine copy of the submission:
            # nothing the visible tests ran can keep what hidden tests give it, and show it.
            result = GradingResult()
            for group in (tests, hidden):
                if group:
                    with self.sandbox.open(prepared.folder, assignment.grader_dir) as session:
                        result.tests += self.plugin.run_tests(group, prepared.folder, session,
                                                              assignment.grader_dir).tests
            restored = prepared.restored

        hidden_names = frozenset(t.name for t in hidden)
        stamp = self.clock.now().strftime("%Y-%m-%dT%H:%M:%SZ")
        record = platform.result_record(GradingReport(
            classroom=assignment.classroom, assignment=assignment.slug,
            assignment_type=declared.mode, owner=user, commit_url=submission.commit.url,
            review_url=submission.commit.review_url, release_url="", date=submission.date,
            graded_at=stamp, points=result.points, max_points=result.max_points,
            tests=tuple(result.tests), hidden=hidden_names))
        late = is_late(submission.date, declared.due)
        summary.update(status="graded", points=result.points, max_points=result.max_points,
                       late=late,
                       tests=[{"name": t.name, "passed": t.passed, "points": t.points,
                               "max_points": t.max_points, "reason": t.reason}
                              for t in result.tests])
        if not publish_result:
            return summary

        if assignment.publish_release:
            body = messages.release_body(submission, template, result, restored, hidden_names,
                                         self.version)
            published = code_host.publish_result(
                submission, messages.release_title(result.points, result.max_points,
                                                   submission.sha7),
                body, stamp)
            record["release"] = published.url
            code_host.attach(published, RESULT_FILE, json.dumps(
                record, indent=2, ensure_ascii=False).encode("utf-8"))
            summary["release"] = published.url
        if assignment.save_score:
            score = {**record, "grader": {"version": self.version,
                                          "engine": self.plugin.engine_version,
                                          "template": template.repo,
                                          "template_sha": template.sha}}
            if late is not None:
                score["late"] = late
            self.scores.add(assignment.organization, assignment.classroom, assignment.slug,
                            declared.mode, score, force=force)
            summary["score"] = "pending save"
        self.graded.add(GradedCommit(
            repo=repo, sha=submission.sha, fingerprint=fingerprint,
            classroom=assignment.classroom, slug=assignment.slug, username=user,
            points=result.points, max_points=result.max_points,
            release_url=summary.get("release")))
        return summary
