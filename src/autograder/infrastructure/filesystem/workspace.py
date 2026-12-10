# SPDX-License-Identifier: AGPL-3.0-or-later
"""The grader's work folder: extracted templates (a disposable cache) and the submissions being
graded.

The folder that gets graded is the student's code with the grader folder (`.grader/`: tests and
engine) and the protected files ALWAYS copied from the assignment template. That way it does not
matter whether the student has touched their tests or their data files.
"""
from __future__ import annotations

import fnmatch
import hashlib
import shutil
import threading
import time
import tomllib
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from ...application.errors import TemplateConfigError
from ...application.ports import Organizations, Workspace
from ...domain.assignment import Assignment
from ...domain.submission import PreparedSubmission, Submission, Template

SETTINGS_FILE = "assignment.toml"


def read_settings(grader_dir: Path) -> dict[str, Any]:
    """The `[assignment]` table of `<grader_dir>/assignment.toml`."""
    path = grader_dir / SETTINGS_FILE
    if not path.is_file():
        raise TemplateConfigError(f"the template has no {path.name} in {grader_dir.name}/",
                                  file=f"{grader_dir.name}/{path.name}")
    try:
        settings: dict[str, Any] = tomllib.loads(
            path.read_text(encoding="utf-8")).get("assignment", {})
    except tomllib.TOMLDecodeError as exc:
        raise TemplateConfigError(f"{grader_dir.name}/{path.name} is not valid TOML: {exc}",
                                  file=f"{grader_dir.name}/{path.name}") from None
    return settings


def folder_fingerprint(folder: Path) -> str:
    """Fingerprint of every file in a folder: names and contents."""
    h = hashlib.sha256()
    for f in sorted(p for p in folder.rglob("*") if p.is_file()):
        h.update(f.relative_to(folder).as_posix().encode())
        h.update(b"\0")
        h.update(f.read_bytes())
    return h.hexdigest()[:16]


def prepare_folder(student_code: Path, template: Template, grader_dir: str) -> list[str]:
    """Replaces the grader folder and the protected files in the submission with those of the
    template. Returns the list of protected files that were restored (for the report)."""
    dest = student_code / grader_dir
    shutil.rmtree(dest, ignore_errors=True)
    if dest.exists():
        dest.unlink()
    shutil.copytree(template.dir / grader_dir, dest)
    restored = []
    for pattern in template.settings.get("protected", []):
        for source in sorted(template.dir.rglob("*")):
            relative = source.relative_to(template.dir).as_posix()
            if source.is_file() and fnmatch.fnmatch(relative, pattern):
                copy = student_code / relative
                copy.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, copy)
                restored.append(relative)
    return restored


class LocalWorkspace(Workspace):
    """Templates and submissions are downloaded with the token of the assignment's
    organization. Extracted templates are shared by commit, but each organization resolves the
    template's ref with its own token first: one cannot use a template only another can read."""

    def __init__(self, work_dir: Path, organizations: Organizations,
                 template_ttl: float = 300.0, max_bytes: int | None = None) -> None:
        self.work_dir = Path(work_dir)
        self.max_bytes = max_bytes       # of each repository, compressed and extracted
        self.organizations = organizations
        self.template_ttl = template_ttl
        self._templates: dict[tuple[str, str, str], tuple[float, Template]] = {}
        self._lock = threading.Lock()

    def template(self, assignment: Assignment) -> Template:
        """The extracted template at its current version (checked every `template_ttl` s)."""
        key = (assignment.organization.lower(), assignment.template, assignment.ref)
        code_host = self.organizations.code_host(assignment.organization)
        with self._lock:
            cached = self._templates.get(key)
            if cached and time.monotonic() - cached[0] < self.template_ttl:
                return cached[1]
            sha = code_host.resolve(assignment.template, assignment.ref)
            if cached and cached[1].sha == sha:
                self._templates[key] = (time.monotonic(), cached[1])
                return cached[1]
            owner, repo = assignment.template.split("/", 1)
            folder = self.work_dir / "templates" / f"{owner}-{repo}-{sha[:12]}"
            if not folder.is_dir():
                temporary = folder.with_name(folder.name + ".tmp")
                shutil.rmtree(temporary, ignore_errors=True)
                code_host.download(assignment.template, sha, temporary, self.max_bytes)
                temporary.rename(folder)
            t = Template(repo=assignment.template, sha=sha, dir=folder,
                         settings=read_settings(folder / assignment.grader_dir))
            self._templates[key] = (time.monotonic(), t)
            return t

    def tests_fingerprint(self, template: Template, grader_dir: str) -> str:
        return folder_fingerprint(template.dir / grader_dir)

    @contextmanager
    def prepare(self, submission: Submission, template: Template, grader_dir: str,
                grader_files: dict[str, bytes]) -> Iterator[PreparedSubmission]:
        folder = (self.work_dir / "submissions"
                  / f"{submission.repo}-{submission.sha7}-{uuid.uuid4().hex[:6]}")
        try:
            code_host = self.organizations.code_host(submission.commit.owner)
            code_host.download(f"{submission.commit.owner}/{submission.repo}", submission.sha,
                               folder, self.max_bytes)
            restored = prepare_folder(folder, template, grader_dir)
            for name, data in grader_files.items():
                (folder / grader_dir / name).write_bytes(data)
            yield PreparedSubmission(folder=folder, restored=restored)
        finally:
            shutil.rmtree(folder, ignore_errors=True)
