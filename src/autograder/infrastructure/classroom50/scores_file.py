# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Classroom 50 `scores.json` file, and how a grading result goes into it.

A score is an `"override": true` entry in `<classroom>/scores.json` of the `classroom50`
repository. It is exactly what the Classroom 50 web writes when a teacher enters a score by hand
(`web/src/domain/assignments/scoreOverride.ts`), so the score shows up on the submissions page and
in the "Download scores" CSV, and the score collector leaves it alone (`collect_scores.py` keeps
entries with override).
"""
from __future__ import annotations

from typing import Any

from ...domain.score import SaveStatus

SCHEMA = "classroom50/scores/v1"
SUBMISSION_PREFIX = "submit/manual-grader-"
# Prefixes of scores written by earlier versions of the grader: they are still ours, not the
# teacher's, so a new grading run may replace them.
LEGACY_SUBMISSION_PREFIXES = ("submit/manual-corrector-",)
OWN_SUBMISSION_PREFIXES = (SUBMISSION_PREFIX, *LEGACY_SUBMISSION_PREFIXES)
MANUAL_PREFIX = "submit/manual-"
MAX_HISTORY = 20


def _is_own(record: dict[str, Any]) -> bool:
    return str(record.get("submission", "")).startswith(OWN_SUBMISSION_PREFIXES)


def _is_teacher_manual(record: dict[str, Any]) -> bool:
    return str(record.get("submission", "")).startswith(MANUAL_PREFIX) and not _is_own(record)


def apply_score(scores: dict[str, Any], slug: str, assignment_type: str, record: dict[str, Any],
                force: bool = False) -> SaveStatus:
    """Puts a grading record into `scores` (modifies the dict). Returns what it did: "new",
    "updated" or "kept" (if the teacher entered a score by hand on the web, it is not overwritten
    unless `force` is set)."""
    scores.setdefault("schema", SCHEMA)
    buckets = scores.setdefault("assignments", {})
    bucket = buckets.setdefault(slug, {"type": assignment_type, "entries": []})
    bucket["type"] = assignment_type
    entries = bucket.setdefault("entries", [])
    owner = record["owner"].strip().lower()
    record = {k: v for k, v in record.items() if k != "assignment"}
    for i, entry in enumerate(entries):
        if str(entry.get("owner", "")).strip().lower() != owner:
            continue
        previous = entry.get("submissions") or []
        if previous and _is_teacher_manual(previous[0]) and not force:
            return "kept"
        # History: earlier grader runs that are not later than this one (when grading what was
        # submitted on time with `until`, whatever came afterwards must not stay in front), and
        # submissions autograded by Classroom 50, if there are any.
        earlier = [s for s in previous if not _is_teacher_manual(s)
                   and not (_is_own(s) and s.get("datetime", "") > record["datetime"])]
        entries[i] = {**entry, "owner": entry.get("owner") or record["owner"],
                      "override": True,
                      "submissions": [record] + earlier[:MAX_HISTORY - 1]}
        return "updated"
    entries.append({"owner": record["owner"], "override": True, "submissions": [record]})
    return "new"
