# SPDX-License-Identifier: AGPL-3.0-or-later
"""The FastAPI application: routers, error mapping and the API docs."""
from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractAsyncContextManager

from fastapi import FastAPI

from ..version import SERVICE_NAME, VERSION
from . import errors
from .routers import (
    assignments_router,
    audit_router,
    default_router,
    grading_router,
    jobs_router,
    organizations_router,
    scores_router,
    session_router,
)
from .tags import TAGS_METADATA

DESCRIPTION = """
Grades Python assignments on your own server and records the scores in Classroom 50, without
GitHub Actions. One deployment serves several subjects, each a GitHub organization with its own
Classroom 50 (`GET /organizations`).

1. Bring in the assignments declared in an organization's Classroom 50 with
   `POST /organizations/{organization}/assignments/sync`, or add one by hand with
   `PUT /organizations/{organization}/classrooms/{classroom}/assignments/{assignment}`.
2. Grade on request with `POST .../assignments/{assignment}/grade`, or turn on push watching
   (off by default) with `PUT .../assignments/{assignment}/watch` to grade every push.
3. Follow the jobs with `GET /jobs`. Scores reach Classroom 50 in batches.

Every endpoint except `/`, `/health` and `/session` needs the API token (press **Authorize**)
or the session cookie of `POST /session`.

Errors are `{"code", "message", "params"}`: `code` is machine-readable, `message` is English.
"""

Lifespan = Callable[[FastAPI], AbstractAsyncContextManager[None]]


def create_api(lifespan: Lifespan | None = None) -> FastAPI:
    app = FastAPI(title=SERVICE_NAME, version=VERSION, description=DESCRIPTION,
                  openapi_tags=TAGS_METADATA, lifespan=lifespan)
    errors.install(app)
    for router in (default_router, session_router, organizations_router, assignments_router,
                   grading_router, jobs_router, scores_router, audit_router):
        app.include_router(router)
    return app

