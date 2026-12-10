# SPDX-License-Identifier: AGPL-3.0-or-later
"""Classroom 50 as the classroom platform.

Classroom 50 keeps its configuration in the `classroom50` repository of the organization: one
folder per classroom with an `assignments.json` and a `scores.json`. Each student repository is
named `<classroom>-<assignment>-<user>`. With "Do not use the built-in autograder"
(`no_autograder`), the student repository is an exact copy of the template, without workflows:
pushes trigger nothing in GitHub Actions.

Every commit to the `classroom50` repository triggers its `publish-pages` workflow, which does
spend Actions minutes. That is why scores are written in ONE commit per classroom, with
`[skip ci]` in the message (GitHub does not run push workflows for those commits).
"""
from __future__ import annotations

import json
import logging
from typing import Any

from ...application.errors import ClassroomNotFound, ExternalServiceError
from ...application.ports import ClassroomPlatform
from ...domain.assignment import Assignment, DeclaredAssignment, TemplateRef
from ...domain.grading import TestOutcome
from ...domain.score import GradingReport, PendingScore, SaveStatus
from ...domain.submission import StudentRepository
from ..github.client import Conflict, GitHub, GitHubError
from ..github.errors import external, github_errors
from .scores_file import SCHEMA, SUBMISSION_PREFIX, apply_score

log = logging.getLogger(__name__)

RESULT_SCHEMA = "classroom50/result/v1"
HIDDEN_DETAIL = "hidden test: details are not shown"
SAVE_ATTEMPTS = 6


def declared_from(classroom: str, data: dict[str, Any]) -> DeclaredAssignment:
    """An entry of `assignments.json` (classroom50/assignments/v1)."""
    t = data.get("template")
    template = None
    if isinstance(t, dict) and t.get("owner") and t.get("repo"):
        template = TemplateRef(repo=f"{t['owner']}/{t['repo']}", branch=t.get("branch") or "main")
    grading = data.get("grading") or {}
    return DeclaredAssignment(
        classroom=classroom, slug=data.get("slug") or "", mode=data.get("mode", "individual"),
        template=template, uses_platform_autograder=data.get("no_autograder") is not True,
        grading_mode=grading.get("mode"), max_points=grading.get("max_points"),
        due=data.get("due"))


def result_row(outcome: TestOutcome, hidden: bool) -> dict[str, Any]:
    """A row of `tests` in result.json. A hidden test says whether it passed, but not why."""
    row: dict[str, Any] = {"test-name": outcome.name, "passed": outcome.passed,
                           "score": outcome.points, "max-score": outcome.max_points}
    if not outcome.passed and outcome.reason:
        row["detail"] = HIDDEN_DETAIL if hidden else outcome.reason
    return row


class Classroom50Platform(ClassroomPlatform):
    name = "Classroom 50"

    def __init__(self, gh: GitHub, organization: str, config_repo: str = "classroom50") -> None:
        self.gh = gh
        self.organization = organization
        self.config_repo = config_repo

    def _assignments_file(self, classroom: str) -> list[dict[str, Any]]:
        text, _ = self.gh.read_file(self.organization, self.config_repo,
                                    f"{classroom}/assignments.json")
        data = json.loads(text)
        found: list[dict[str, Any]] = (data.get("assignments", []) if isinstance(data, dict)
                                       else data)
        return found

    def check_access(self) -> None:
        """Reads the root of the configuration repository: it fails if the token is wrong,
        expired, or cannot see the repository."""
        with github_errors():
            self.gh.get(f"/repos/{self.organization}/{self.config_repo}/contents")

    def list_classrooms(self) -> list[str]:
        """The folders of the `classroom50` repository with an assignments.json."""
        with github_errors():
            entries = self.gh.get(f"/repos/{self.organization}/{self.config_repo}/contents")
        classrooms = []
        for entry in entries:
            if entry.get("type") != "dir" or entry["name"].startswith("."):
                continue
            try:
                self._assignments_file(entry["name"])
            except GitHubError as exc:
                if exc.status == 404:
                    continue
                raise external(exc) from None
            classrooms.append(entry["name"])
        return classrooms

    def declared_assignments(self, classroom: str) -> list[DeclaredAssignment]:
        try:
            raw = self._assignments_file(classroom)
        except GitHubError as exc:
            if exc.status == 404:
                raise ClassroomNotFound(exc.message, classroom=classroom) from None
            raise external(exc) from None
        return [declared_from(classroom, a) for a in raw]

    def student_repository(self, assignment: Assignment, user: str) -> str:
        return f"{assignment.classroom}-{assignment.slug}-{user}"

    def student_repositories(self, assignment: Assignment) -> list[StudentRepository]:
        """A single paginated query to the organization (100 repositories per page) covers
        every student: no need for one query per student to find out who has pushed."""
        prefix = f"{assignment.classroom}-{assignment.slug}-"
        # Other assignments whose name starts the same way ("lab-02" and "lab-02-b"): their
        # repositories do not belong to this one.
        others = [f"{assignment.classroom}-{a.slug}-"
                  for a in self.declared_assignments(assignment.classroom)
                  if a.slug != assignment.slug
                  and f"{assignment.classroom}-{a.slug}-".startswith(prefix)]
        result = []
        with github_errors():
            for repo in self.gh.paginate(f"/orgs/{self.organization}/repos", type="all",
                                         sort="pushed", direction="desc"):
                name = repo["name"]
                if not name.startswith(prefix) or any(name.startswith(o) for o in others):
                    continue
                user = name[len(prefix):]
                if user:
                    result.append(StudentRepository(user=user, repo=name,
                                                    pushed_at=repo.get("pushed_at") or ""))
        return result

    def result_record(self, report: GradingReport) -> dict[str, Any]:
        """The result in the Classroom 50 format (classroom50/result/v1).

        Its `submission` starts with "submit/manual-", so the Classroom 50 web treats it as a
        manual score (one that can be deleted from the web)."""
        return {
            "schema": RESULT_SCHEMA,
            "classroom": report.classroom,
            "assignment": report.assignment,
            "assignment_type": report.assignment_type,
            "owner": report.owner,
            "submission": SUBMISSION_PREFIX + report.graded_at.replace(":", "-"),
            "commit": report.commit_url,
            "release": report.release_url or report.commit_url,
            "review": report.review_url,
            "datetime": report.date,
            "graded_at": report.graded_at,
            "score": report.points,
            "max-score": report.max_points,
            "tests": [result_row(t, t.name in report.hidden) for t in report.tests],
        }

    def save_scores(self, classroom: str,
                    scores: list[PendingScore]) -> dict[tuple[str, str, str], SaveStatus]:
        path = f"{classroom}/scores.json"
        for attempt in range(SAVE_ATTEMPTS):
            try:
                try:
                    text, sha = self.gh.read_file(self.organization, self.config_repo, path)
                    data = json.loads(text)
                except GitHubError as exc:
                    if exc.status != 404:
                        raise
                    data, sha = {"schema": SCHEMA, "assignments": {}}, None
                summary: dict[tuple[str, str, str], SaveStatus] = {}
                for row in scores:
                    summary[(classroom, row.slug, row.owner.lower())] = apply_score(
                        data, row.slug, row.assignment_type, dict(row.record), row.force)
                changes = [k for k, v in summary.items() if v != "kept"]
                if changes:
                    message = (f"Grader: {len(changes)} score(s) in {classroom} "
                               f"({', '.join(sorted({k[1] for k in changes}))}) [skip ci]")
                    self.gh.write_file(
                        self.organization, self.config_repo, path,
                        json.dumps(data, indent=2, ensure_ascii=False) + "\n", message, sha)
                return summary
            except Conflict:
                log.info("scores.json of %s changed while writing; retrying (%d)",
                         classroom, attempt + 1)
            except GitHubError as exc:
                raise external(exc) from None
        raise ExternalServiceError(f"could not write {path} after {SAVE_ATTEMPTS} attempts",
                                   service="GitHub", status=409)
