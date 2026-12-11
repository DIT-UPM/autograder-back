# SPDX-License-Identifier: AGPL-3.0-or-later
"""Principles of the security model whose tests are not an attack on the grade. The map from
each principle to its tests is in docs/security.md of the Autograder repository."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from autograder.application.errors import SandboxError
from autograder.infrastructure.local.sandbox import LocalSandbox

ROOT = Path(__file__).parents[2]
SECRETS = re.compile(
    r"gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{60,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----|AKIA[0-9A-Z]{16}")
SKIP = {".git", ".venv", "node_modules", "__pycache__", ".mypy_cache", ".ruff_cache",
        ".pytest_cache"}


def _files() -> list[Path]:
    return [p for p in ROOT.rglob("*")
            if p.is_file() and not SKIP & set(p.relative_to(ROOT).parts)]


def test_7_no_secrets_in_the_repository():
    found = [str(p.relative_to(ROOT)) for p in _files()
             if SECRETS.search(p.read_bytes().decode("utf-8", "replace"))]
    assert found == []
    assert not [p for p in _files() if p.name == ".env" or p.suffix in (".pem", ".key")]


def test_6_student_code_never_runs_unisolated_by_accident(tmp_path):
    with pytest.raises(SandboxError, match="SANDBOX_INSECURE"), \
            LocalSandbox().open(tmp_path, ".grader"):
        pass
