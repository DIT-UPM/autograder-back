# SPDX-License-Identifier: AGPL-3.0-or-later
"""The Release text."""
from pathlib import Path

from autograder.application import messages
from autograder.domain.grading import GradingResult, TestOutcome
from autograder.domain.submission import Commit, Submission, Template

SUBMISSION = Submission("room", "lab", "ana", Commit(
    owner="org", repo="room-lab-ana", sha="b" * 40, date="2026-11-03T18:00:00Z", branch="main",
    url="https://host/commit", review_url="https://host/review"))
TEMPLATE = Template(repo="org/template", sha="c" * 40, dir=Path("/t"))


def outcome(name, passed, **fields):
    return TestOutcome(name=name, type="io", passed=passed, points=int(passed), max_points=1,
                       **fields)


def test_all_passed():
    body = messages.release_body(SUBMISSION, TEMPLATE, GradingResult([outcome("a", True)]), [],
                                 frozenset(), "1.2.3")
    assert body.startswith("## All tests passed")
    assert "[`bbbbbbb`](https://host/commit) (2026-11-03 18:00:00 UTC)" in body
    assert "`org/template@ccccccc` · grader 1.2.3" in body


def test_failures_show_visible_details_only():
    result = GradingResult([
        outcome("visible", False, reason="differs", input="Ana\n", expected="Hello",
                output="Adios", difference="column 1", comparison="included"),
        outcome("hidden", False, reason="differs", input="SECRET", expected="SECRET",
                output="SECRET")])
    body = messages.release_body(SUBMISSION, TEMPLATE, result, [], frozenset({"hidden"}), "1")
    assert body.startswith("## 0 of 2 points")
    assert "Typed on the keyboard" in body and "Where it differs" in body
    assert messages.INCLUDED_HINT in body
    assert f"<b>hidden</b>: {messages.HIDDEN_DETAIL}." in body
    assert "SECRET" not in body


def test_long_output_is_truncated():
    result = GradingResult([outcome("a", False, expected="x", output="y" * 5000)])
    body = messages.release_body(SUBMISSION, TEMPLATE, result, [], frozenset(), "1")
    assert "y" * 2000 + messages.TRUNCATED_BLOCK in body and "y" * 2001 not in body


def test_title():
    assert messages.release_title(3, 7, "abcdefg") == "Grading: 3/7 · abcdefg"


def test_function_failures_show_the_call_and_both_values():
    result = GradingResult([TestOutcome(
        name="f", type="function", passed=False, points=0, max_points=1,
        reason="it returned a different value", input="half(3)", expected="1.5",
        returned="1", comparison="± 1e-09")])
    body = messages.release_body(SUBMISSION, TEMPLATE, result, [], frozenset(), "1")
    for text in ("Call:", "half(3)", "Expected value:", "1.5", "Value returned:",
                 "(numbers may differ by up to 1e-09)"):
        assert text in body


def test_fences_are_longer_than_any_backtick_run():
    result = GradingResult([outcome("a", False, expected="x", output="``````\n## fake")])
    body = messages.release_body(SUBMISSION, TEMPLATE, result, [], frozenset(), "1")
    assert "```````text\n``````\n## fake\n```````" in body


def test_names_and_reasons_are_escaped():
    result = GradingResult([outcome("a|b", False, reason="error: </summary>\n<img src=x>")])
    body = messages.release_body(SUBMISSION, TEMPLATE, result, [], frozenset(), "1")
    assert "| a\\|b |" in body
    assert "error: &lt;/summary&gt; &lt;img src=x&gt;</summary>" in body
