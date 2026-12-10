# SPDX-License-Identifier: AGPL-3.0-or-later
"""Logging in with the administrator secret, sessions, failed logins, and the audit log."""
from datetime import timedelta

import pytest

from autograder.application.errors import NotAuthenticated, TooManyAttempts
from unit.conftest import SECRET


def test_login_gives_a_session_and_stores_only_its_hash(world):
    sessions = world.services.sessions
    new = sessions.login(SECRET, "10.0.0.1")
    assert new.session.expires_at == world.clock.now() + timedelta(hours=12)
    assert new.value not in world.sessions.items
    assert sessions.current(new.value) == new.session
    sessions.logout(new.value)
    with pytest.raises(NotAuthenticated):
        sessions.current(new.value)


def test_a_session_expires(world):
    new = world.services.sessions.login(SECRET, "10.0.0.1")
    world.clock.advance(12 * 3600)
    with pytest.raises(NotAuthenticated, match="expired"):
        world.services.sessions.current(new.value)


def test_a_wrong_secret_is_refused(world):
    with pytest.raises(NotAuthenticated):
        world.services.sessions.login("guess", "10.0.0.1")
    with pytest.raises(NotAuthenticated):
        world.services.sessions.current("made-up")
    assert not world.services.sessions.is_secret("guess")


def test_repeated_failures_lock_the_client_out_for_a_while(world):
    sessions = world.services.sessions
    for _ in range(5):
        with pytest.raises(NotAuthenticated):
            sessions.login("guess", "10.0.0.1")
    with pytest.raises(TooManyAttempts) as error:
        sessions.login(SECRET, "10.0.0.1")              # even the right secret, for now
    assert error.value.retry_after == 15 * 60 + 1
    assert sessions.login(SECRET, "10.0.0.2")           # another client is not affected
    world.clock.advance(15 * 60)
    assert sessions.login(SECRET, "10.0.0.1")


def test_the_secret_never_shows_in_repr(world):
    assert SECRET not in repr(world.services.sessions)


def test_sensitive_actions_go_to_the_audit_log(world):
    world.configure()
    world.platform.students[("room", "lab")] = []
    hidden = [{"name": "h1", "run": "x", "input": "secret input", "expected": "secret output",
               "points": 2}]
    world.services.hidden_tests.put("org", "room", "lab", hidden)
    world.services.hidden_tests.delete("org", "room", "lab")
    world.services.request_grading.execute("org", "room", "lab", ["ana"], force=True)
    world.services.request_grading.execute("org", "room", "lab", ["luis"])   # not forced
    world.services.assignments.delete("org", "room", "lab")

    entries = world.services.audit.find("org")
    assert [e.action for e in entries] == ["assignment_removed", "grading_forced",
                                           "hidden_tests_removed", "hidden_tests_set"]
    assert entries[-1].details == {"before": 0, "after": 1, "points": 2, "names": ["h1"]}
    assert entries[1].details["students"] == ["ana"]
    assert all(e.at == world.clock.now() for e in entries)
    assert "secret" not in repr(entries)          # never a hidden test's input or output
    assert world.services.audit.find("elsewhere") == []


def test_sync_removals_go_to_the_audit_log(world):
    world.configure()
    world.platform.classrooms["room"] = []          # no longer declared
    world.services.sync_assignments.execute("org", dry_run=True, remove_missing=True)
    assert world.audit.entries == []
    world.services.sync_assignments.execute("org", remove_missing=True)
    [entry] = world.audit.entries
    assert (entry.action, entry.slug, entry.details["by"]) == ("assignment_removed", "lab",
                                                               "sync")
