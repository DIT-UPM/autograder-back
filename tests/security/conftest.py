# SPDX-License-Identifier: AGPL-3.0-or-later
"""The attack harness: grade a submission made of the example assignment plus attack files,
through the whole service (fake GitHub, PostgreSQL, the real plugin and sandbox)."""
from __future__ import annotations

from typing import Any

import pytest

from conftest import ORG, SOLUTION, template_files
from security.harness import ASSIGNMENT, CLASSROOM, Graded


@pytest.fixture
def attack(env):
    """grade(files, solved=..., hidden=..., user=..., date=..., pushed_at=..., **execute_args)"""
    gh, ctx, _ = env

    def grade(files: dict[str, str | bytes] | None = None, *, solved: tuple[str, ...] = (),
              hidden: list[dict[str, Any]] | None = None, user: str = "eve",
              date: str = "2026-11-03T18:00:00Z", pushed_at: str | None = None,
              **execute: Any) -> Graded:
        tree = template_files()
        for name in solved:
            tree[name] = (SOLUTION / name).read_bytes()
        for name, content in (files or {}).items():
            tree[name] = content.encode() if isinstance(content, str) else content
        repo = f"{CLASSROOM}-{ASSIGNMENT}-{user}"
        gh.commit(repo, tree, date, pushed_at=pushed_at)
        if hidden is not None:
            ctx.services.hidden_tests.put(ORG, CLASSROOM, ASSIGNMENT, hidden)
        current = ctx.assignments.get(ORG, CLASSROOM, ASSIGNMENT)
        summary = ctx.services.grade_submission.execute(current, user, **execute)
        releases = gh.releases.get(repo, [])
        return Graded(summary, releases[-1]["body"] if releases else "")

    return grade
