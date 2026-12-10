# SPDX-License-Identifier: AGPL-3.0-or-later
"""Message catalog: every text the service writes for students (the Release). English only for
now; keep all student-facing strings here so that they can be translated in one place."""
from __future__ import annotations

import html
import re

from ..domain.grading import GradingResult
from ..domain.submission import Submission, Template

BODY_LIMIT = 120_000     # GitHub accepts 125,000 characters in a Release body
BLOCK_LIMIT = 2000       # characters of each output block

HIDDEN_DETAIL = "hidden test: details are not shown"
ALL_PASSED = "All tests passed"
POINTS = "{points} of {max_points} points"
TITLE = "Grading: {points}/{max_points} · {sha7}"
GRADED_COMMIT = "Grading of commit [`{sha7}`]({url}) ({date})."
TABLE_HEADER = ("| | Test | Points |", "|---|---|---|")
WHAT_FAILED = "### What failed"
RUN_AGAIN = "You can run each visible test again on your computer with `python check.py`."
TYPED_INPUT = "Typed on the keyboard:"
WHERE_IT_DIFFERS = "Where it differs:"
EXPECTED_OUTPUT = "Expected output:"
YOUR_OUTPUT = "Your output:"
NOTHING = "(nothing)"
INCLUDED_HINT = ("Your output may contain more text (for example, the `input()` prompts), but it "
                 "must contain the expected output exactly as is, with the same spaces.")
OUTPUT = "Output:"
CALL = "Call:"
EXPECTED_VALUE = "Expected value:"
RETURNED_VALUE = "Value returned:"
WITHIN = "(numbers may differ by up to {margin})"
PROGRAM_ERROR = "Program error:"
RESTORED = "The original assignment files were used for grading instead of yours: {files}."
FOOTER = ("<sub>Graded on the course servers · tests from `{repo}@{sha7}` · "
          "grader {version}</sub>")
TRUNCATED_BLOCK = "\n… (truncated)"
TRUNCATED_BODY = "\n\n… (report truncated: it is too long)"


def release_title(points: int, max_points: int, sha7: str) -> str:
    return TITLE.format(points=points, max_points=max_points, sha7=sha7)


def _truncate(text: str, limit: int = BLOCK_LIMIT) -> str:
    return text if len(text) <= limit else text[:limit] + TRUNCATED_BLOCK


def _block(text: str) -> str:
    """A code block whose fence is longer than any run of backticks in the text, so that nothing
    in it (student output) can close it and be rendered as part of the report."""
    text = _truncate(text)
    longest = max((len(run) for run in re.findall(r"`+", text)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}text\n{text}\n{fence}"


def _inline(text: str) -> str:
    """Text on one line of HTML (a test name, a reason with the student's last error line)."""
    return html.escape(" ".join(text.split()))


def _cell(text: str) -> str:
    return _inline(text).replace("|", "\\|")


def release_body(submission: Submission, template: Template, result: GradingResult,
                 restored: list[str], hidden: frozenset[str], version: str) -> str:
    """The text of the Release, written for a first-year student."""
    p, m = result.points, result.max_points
    title = ALL_PASSED if p == m and m else POINTS.format(points=p, max_points=m)
    date = submission.date.replace("T", " ").replace("Z", " UTC")
    lines = [f"## {title}", "",
             GRADED_COMMIT.format(sha7=submission.sha7, url=submission.commit.url, date=date),
             "", *TABLE_HEADER]
    for t in result.tests:
        mark = "✅" if t.passed else "❌"
        lines.append(f"| {mark} | {_cell(t.name)} | {t.points}/{t.max_points} |")
    failures = [t for t in result.tests if not t.passed]
    if failures:
        lines += ["", WHAT_FAILED, "", RUN_AGAIN]
        for t in failures:
            if t.name in hidden:
                lines += ["", f"<b>{_inline(t.name)}</b>: {HIDDEN_DETAIL}."]
                continue
            lines += ["", "<details>",
                      f"<summary><b>{_inline(t.name)}</b>: {_inline(t.reason)}</summary>", ""]
            if t.type == "io":
                if t.input:
                    lines += [TYPED_INPUT, "", _block(t.input), ""]
                if t.difference:
                    lines += [WHERE_IT_DIFFERS, "", _block(t.difference), ""]
                lines += [EXPECTED_OUTPUT, "", _block(t.expected), "",
                          YOUR_OUTPUT, "", _block(t.output or NOTHING), ""]
                if t.comparison == "included":
                    lines += [INCLUDED_HINT, ""]
            elif t.type == "function":
                lines += [CALL, "", _block(t.input), "", EXPECTED_VALUE, "", _block(t.expected), ""]
                if t.comparison:
                    lines += [WITHIN.format(margin=t.comparison.lstrip("± ")), ""]
                if t.returned:
                    lines += [RETURNED_VALUE, "", _block(t.returned), ""]
                if t.output:
                    lines += [OUTPUT, "", _block(t.output), ""]
            elif t.output:
                lines += [OUTPUT, "", _block(t.output), ""]
            if t.error.strip():
                lines += [PROGRAM_ERROR, "", _block(t.error), ""]
            lines.append("</details>")
    if restored:
        lines += ["", RESTORED.format(files=", ".join(f"`{f}`" for f in restored))]
    lines += ["", "---", FOOTER.format(repo=template.repo, sha7=template.sha7, version=version)]
    body = "\n".join(lines)
    if len(body) > BODY_LIMIT:
        body = body[:BODY_LIMIT] + TRUNCATED_BODY
    return body
