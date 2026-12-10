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
    FakePlatform,
    FakePlugin,
    FakeSandbox,
    FakeWorkspace,
    FixedClock,
    MemoryAssignments,
    MemoryGradedCommits,
    MemoryJobs,
    MemoryPendingScores,
    declared,
)


@dataclass
class World:
    clock: FixedClock
    assignments: MemoryAssignments
    jobs: MemoryJobs
    pending: MemoryPendingScores
    graded: MemoryGradedCommits
    platform: FakePlatform
    code_host: FakeCodeHost
    workspace: FakeWorkspace
    sandbox: FakeSandbox
    plugin: FakePlugin
    services: Services

    def configure(self, slug: str = "lab", classroom: str = "room", **changes: object
                  ) -> Assignment:
        """An assignment the platform declares and the service grades."""
        if not any(d.slug == slug for d in self.platform.classrooms.get(classroom, [])):
            self.platform.declare(declared(slug, classroom))
        return self.assignments.add(Assignment(classroom=classroom, slug=slug,
                                               template="org/template", **changes))  # type: ignore[arg-type]


@pytest.fixture
def world(tmp_path: Path) -> World:
    clock = FixedClock()
    parts = dict(clock=clock, assignments=MemoryAssignments(clock), jobs=MemoryJobs(),
                 pending=MemoryPendingScores(), graded=MemoryGradedCommits(),
                 platform=FakePlatform(),
                 code_host=FakeCodeHost(), workspace=FakeWorkspace(tmp_path),
                 sandbox=FakeSandbox(), plugin=FakePlugin())
    services = build_services(
        platform=parts["platform"], code_host=parts["code_host"],
        workspace=parts["workspace"], sandbox=parts["sandbox"], plugin=parts["plugin"],
        assignments=parts["assignments"], jobs=parts["jobs"], pending_scores=parts["pending"],
        graded=parts["graded"], clock=clock)
    return World(**parts, services=services)  # type: ignore[arg-type]
