# SPDX-License-Identifier: AGPL-3.0-or-later
"""Several organizations (one per subject) in one deployment: their data stays apart, each is
reached with its own adapters, and one failing does not stop the others."""
import pytest

from autograder.application.errors import OrganizationNotFound, ScoresNotSaved
from autograder.domain.submission import StudentRepository


@pytest.fixture
def two(world):
    """A second organization, "other", with a classroom and an assignment of the same names."""
    platform, code_host = world.organizations.add("other")
    return platform, code_host


def students(platform, code_host, *names):
    platform.students[("room", "lab")] = [
        StudentRepository(user=n, repo=f"room-lab-{n}", pushed_at="2026-11-01T00:00:00Z")
        for n in names]
    for n in names:
        code_host.push(f"room-lab-{n}")


def test_same_names_in_two_organizations_stay_apart(world, two):
    world.configure()
    world.configure(organization="other", hidden_tests=[{"name": "h", "run": "x", "points": 1}])
    ours = world.services.assignments.get("org", "room", "lab")
    theirs = world.services.assignments.get("other", "room", "lab")
    assert ours.hidden_tests is None and theirs.hidden_tests
    assert [a.organization for a in world.services.assignments.list_all("other")] == ["other"]
    world.services.assignments.delete("other", "room", "lab")
    assert world.services.assignments.get("org", "room", "lab") == ours


def test_each_organization_is_graded_with_its_own_adapters(world, two):
    platform, code_host = two
    world.configure()
    theirs = world.configure(organization="other")
    students(platform, code_host, "ana")
    students(world.platform, world.code_host, "ana")

    request = world.services.request_grading.execute("other", "room", "lab")
    assert len(request.jobs) == 1
    assert world.jobs.get(request.jobs[0]).organization == "other"
    summary = world.services.grade_submission.execute(theirs, "ana")
    assert summary["organization"] == "other"
    assert [p["url"] for p in code_host.published] == [summary["release"]]
    assert summary["release"].startswith("https://host/other/")
    assert world.code_host.published == []           # nothing through "org"'s code host
    [pending] = world.pending.list_all()
    assert (pending.organization, pending.classroom) == ("other", "room")


def test_scores_of_a_failing_organization_stay_pending_and_others_are_saved(world, two):
    platform, _ = two
    record = {"owner": "ana", "score": 1, "max-score": 2, "graded_at": "x"}
    world.pending.add("org", "room", "lab", "individual", record)
    world.pending.add("other", "room", "lab", "individual", record)
    world.platform.reachable = False                 # "org"'s token expired
    with pytest.raises(ScoresNotSaved, match="org/room: Bad credentials"):
        world.services.save_scores.execute()
    assert [c for c, _ in platform.saved] == ["room"]
    assert [(s.organization, s.owner) for s in world.pending.list_all()] == [("org", "ana")]


def test_a_failing_organization_does_not_stop_watching_the_others(world, two):
    platform, code_host = two
    world.configure(watch_enabled=True)
    world.configure(organization="other", watch_enabled=True)
    students(platform, code_host, "ana")
    world.platform.reachable = False
    world.services.watch_pushes.run_due()
    assert [j.organization for j in world.jobs.items.values()] == ["other"]


def test_list_organizations_and_their_state(world, two):
    world.platform.reachable = False
    states = {s.name: s for s in world.services.organizations.execute()}
    assert states["other"].ok is True
    assert states["org"].ok is False and states["org"].error == "Bad credentials"
    health = world.services.health.execute()
    assert (health.organizations, health.organizations_failing) == (2, 1)
    assert health.status == "degraded"


def test_organization_names_ignore_case(world, two):
    assert world.services.organizations.canonical("OTHER") == "other"
    with pytest.raises(OrganizationNotFound) as error:
        world.services.organizations.canonical("elsewhere")
    assert error.value.params == {"organization": "elsewhere"}


def test_classrooms_of_an_organization(world, two):
    world.configure(organization="other", classroom="group-b")
    assert world.services.organizations.classrooms("other") == ["group-b"]
    assert world.services.organizations.classrooms("org") == []
