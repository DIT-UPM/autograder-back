# SPDX-License-Identifier: AGPL-3.0-or-later
"""The use cases wired to in-memory fakes of every port."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from autograder.application.services import Services, build_services
from autograder.domain.assignment import Assignment
from unit.fakes import (
    FakeCodeHost,
    FakeOrganizations,
    FakePlatform,
    FakePlugin,
    FakeSandbox,
    FakeWorkspace,
    FixedClock,
    MemoryAssignments,
    MemoryAudit,
    MemoryGradedCommits,
    MemoryJobs,
    MemoryPendingScores,
    MemorySessions,
    declared,
)

ORG = "org"
SECRET = "unit-secret"


@dataclass
class World:
    clock: FixedClock
    assignments: MemoryAssignments
    jobs: MemoryJobs
    pending: MemoryPendingScores
    graded: MemoryGradedCommits
    sessions: MemorySessions
    audit: MemoryAudit
    organizations: FakeOrganizations
    platform: FakePlatform          # of the first organization, "org"
    code_host: FakeCodeHost         # of "org"
    workspace: FakeWorkspace
    sandbox: FakeSandbox
    plugin: FakePlugin
    services: Services

    def configure(self, slug: str = "lab", classroom: str = "room", organization: str = ORG,
                  **changes: object) -> Assignment:
        """An assignment the organization's platform declares and the service grades."""
        platform = self.organizations.items[organization][0]
        if not any(d.slug == slug for d in platform.classrooms.get(classroom, [])):
            platform.declare(declared(slug, classroom))
        return self.assignments.add(Assignment(organization=organization, classroom=classroom,
                                               slug=slug, template=f"{organization}/template",
                                               **changes))  # type: ignore[arg-type]


@pytest.fixture
def world(tmp_path: Path) -> World:
    clock = FixedClock()
    organizations = FakeOrganizations()
    platform, code_host = organizations.add(ORG)
    parts = dict(clock=clock, assignments=MemoryAssignments(clock), jobs=MemoryJobs(),
                 pending=MemoryPendingScores(), graded=MemoryGradedCommits(),
                 sessions=MemorySessions(), audit=MemoryAudit(clock),
                 organizations=organizations, platform=platform, code_host=code_host,
                 workspace=FakeWorkspace(tmp_path), sandbox=FakeSandbox(), plugin=FakePlugin())
    services = build_services(
        organizations=organizations, workspace=parts["workspace"], sandbox=parts["sandbox"],
        plugin=parts["plugin"], assignments=parts["assignments"], jobs=parts["jobs"],
        pending_scores=parts["pending"], graded=parts["graded"], sessions=parts["sessions"],
        audit=parts["audit"], clock=clock, admin_secret=SECRET)
    return World(**parts, services=services)  # type: ignore[arg-type]
