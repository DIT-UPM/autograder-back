# SPDX-License-Identifier: AGPL-3.0-or-later
"""GitHub as the code host: student repositories, templates and Releases.

No call here triggers GitHub Actions: reading repositories, downloading code and creating
Releases."""
from __future__ import annotations

import io
import tarfile
from datetime import UTC, datetime
from pathlib import Path

from ...application.ports import CodeHost, PublishedResult
from ...domain.submission import Commit, Submission
from .client import GitHub, GitHubError
from .errors import github_errors

TAG_PREFIX = "grading/"


def iso_date(text: str) -> str:
    """Normalizes a GitHub date to "YYYY-MM-DDTHH:MM:SSZ" in UTC."""
    d = datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(UTC)
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def extract_tarball(data: bytes, dest: Path) -> None:
    """Extracts a GitHub tarball, dropping the root folder ("org-repo-sha/").

    Uses the tarfile `data` filter: it rejects absolute paths, `..`, links that leave the folder,
    devices and special permissions. A student cannot write outside `dest`."""
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        members = []
        for m in tar.getmembers():
            parts = m.name.split("/", 1)
            if len(parts) < 2 or not parts[1]:
                continue
            m.name = parts[1]
            if m.islnk() or m.issym():
                continue  # links are not needed for grading and are a way out
            members.append(m)
        tar.extractall(dest, members=members, filter="data")


class GitHubCodeHost(CodeHost):
    def __init__(self, gh: GitHub, organization: str, web: str = "https://github.com") -> None:
        self.gh = gh
        self.organization = organization
        self.web = web.rstrip("/")

    def latest_commit(self, repo: str, until: str | None = None) -> Commit:
        """The head of the default branch, or what it was at `until`, dated by when it was
        PUSHED (GitHub's time), never by the commit's own date, which the student sets."""
        org = self.organization
        limit = iso_date(until) if until else None
        with github_errors():
            info = self.gh.get(f"/repos/{org}/{repo}")
            branch = info["default_branch"]
            head = None
            # Newest first: pushes, force pushes, merges and the branch's creation.
            for event in self.gh.paginate(f"/repos/{org}/{repo}/activity",
                                          ref=f"refs/heads/{branch}"):
                after = event.get("after") or ""
                if event.get("activity_type") == "branch_deletion" or not after.strip("0"):
                    continue
                pushed = iso_date(event["timestamp"])
                if limit is None or pushed <= limit:
                    head = (after, pushed)
                    break
            if head is None:
                raise GitHubError(404, f"{repo} has no pushes to {branch}"
                                  + (f" before {until}" if until else ""))
        sha, pushed = head
        repo_url = f"{self.web}/{org}/{repo}"
        return Commit(owner=org, repo=repo, sha=sha, date=pushed, branch=branch,
                      url=f"{repo_url}/commit/{sha}",
                      # The `feedback` branch is frozen at the initial commit (Classroom 50 opens
                      # it with the "Feedback" pull request): the comparison shows everything the
                      # student has done.
                      review_url=f"{repo_url}/compare/feedback...{sha}")

    def resolve(self, repo: str, ref: str) -> str:
        with github_errors():
            sha: str = self.gh.get(f"/repos/{repo}/commits/{ref}")["sha"]
        return sha

    def download(self, repo: str, sha: str, dest: Path) -> None:
        owner, name = repo.split("/", 1)
        with github_errors():
            data = self.gh.download_tarball(owner, name, sha)
        extract_tarball(data, dest)

    def publish_result(self, submission: Submission, title: str, body: str,
                       stamp: str) -> PublishedResult:
        """Creates a Release (and its tag) on the graded commit."""
        tag = f"{TAG_PREFIX}{stamp.replace(':', '-')}-{submission.sha7}"
        with github_errors():
            release = self.gh.send(
                "POST", f"/repos/{submission.commit.owner}/{submission.repo}/releases", {
                    "tag_name": tag,
                    "target_commitish": submission.sha,
                    "name": title,
                    "body": body,
                    "make_latest": "true",
                })
        return PublishedResult(url=release["html_url"], handle=release["upload_url"])

    def attach(self, published: PublishedResult, name: str, data: bytes) -> None:
        with github_errors():
            self.gh.upload_asset(published.handle, name, data)
