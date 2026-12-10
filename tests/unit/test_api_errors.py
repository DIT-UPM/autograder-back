# SPDX-License-Identifier: AGPL-3.0-or-later
"""Every error leaves the API as {"code", "message", "params"}."""
import pytest
from fastapi.testclient import TestClient

from autograder.api.app import create_api
from autograder.application.errors import ExternalServiceError
from unit.conftest import SECRET

AUTH = {"Authorization": f"Bearer {SECRET}"}
ROOM = "/organizations/org/classrooms/room/assignments"


@pytest.fixture
def client(world):
    app = create_api()
    app.state.services = world.services
    with TestClient(app) as c:
        yield c


def test_unauthorized(client):
    r = client.get("/organizations/org/assignments")
    assert r.status_code == 401 and r.headers["www-authenticate"] == "Bearer"
    assert r.json() == {"code": "unauthorized", "message": "missing API token or session",
                        "params": {}}


def test_not_found_with_params(client):
    r = client.get(f"{ROOM}/nope", headers=AUTH)
    assert r.status_code == 404
    assert r.json() == {"code": "assignment_not_configured",
                        "message": "assignment org/room/nope is not configured",
                        "params": {"organization": "org", "classroom": "room",
                                   "assignment": "nope"}}


def test_organization_not_found(client):
    r = client.get("/organizations/elsewhere/assignments", headers=AUTH)
    assert r.status_code == 404
    assert r.json()["code"] == "organization_not_found"
    assert r.json()["params"] == {"organization": "elsewhere"}


def test_unknown_route(client):
    r = client.get("/nowhere", headers=AUTH)
    assert r.status_code == 404 and r.json()["code"] == "not_found"


def test_validation_error(client):
    r = client.put(f"{ROOM}/lab/watch", headers=AUTH,
                   json={"enabled": True, "interval_seconds": 1})
    assert r.status_code == 422
    body = r.json()
    assert body["code"] == "validation_error"
    assert body["params"]["errors"][0]["loc"] == ["body", "interval_seconds"]


def test_invalid_request(client, world):
    world.configure()
    r = client.put(f"{ROOM}/lab/hidden-tests", headers=AUTH,
                   json={"tests": [{"name": "visible 1", "run": "x"}]})
    assert r.status_code == 422
    assert r.json()["code"] == "hidden_test_name_clash"
    assert r.json()["params"] == {"names": ["visible 1"]}


def test_external_service_error(client, world, monkeypatch):
    world.configure()

    def down(assignment):
        raise ExternalServiceError("GitHub 502 at /orgs: bad gateway", service="GitHub",
                                   status=502)
    monkeypatch.setattr(world.platform, "student_repositories", down)
    r = client.get(f"{ROOM}/lab/students", headers=AUTH)
    assert r.status_code == 502
    assert r.json() == {"code": "external_service_error",
                        "message": "GitHub 502 at /orgs: bad gateway",
                        "params": {"service": "GitHub", "status": 502}}


def test_errors_are_documented(client):
    schema = client.get("/openapi.json").json()
    path = "/organizations/{organization}/classrooms/{classroom}/assignments/{assignment}"
    responses = schema["paths"][path]["get"]["responses"]
    assert responses["404"]["content"]["application/json"]["schema"]["$ref"].endswith("/ErrorOut")
