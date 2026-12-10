# SPDX-License-Identifier: AGPL-3.0-or-later
"""Attacks against the real Docker sandbox. They need Docker and the sandbox image:

    docker build -t grader-sandbox:test sandbox/python
    SANDBOX_TEST_IMAGE=grader-sandbox:test pytest -m docker

The grader must run as uid 10001, like in its image, so that the student code owns its copy."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

HERE = Path(__file__).parent


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if HERE in Path(str(item.path)).parents:
            item.add_marker(pytest.mark.docker)


@pytest.fixture
def sandbox_config() -> dict:
    image = os.environ.get("SANDBOX_TEST_IMAGE")
    if not image:
        pytest.skip("SANDBOX_TEST_IMAGE is not set")
    return {"type": "docker", "image": image, "memory": "256m", "cpus": "1", "processes": 64}
