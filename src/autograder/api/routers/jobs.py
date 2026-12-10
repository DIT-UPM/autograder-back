# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query

from ..auth import require_access
from ..dependencies import ServicesDep
from ..errors import ERROR_RESPONSES
from ..presenters import job_out
from ..schemas import JobOut
from ..tags import BASE_JOBS_ENDPOINT, JOBS_TAG

jobs_router = APIRouter(prefix=BASE_JOBS_ENDPOINT, tags=[JOBS_TAG],
                        dependencies=[Depends(require_access)], responses=ERROR_RESPONSES)


@jobs_router.get("", response_model=list[JobOut], summary="Grading jobs, newest first")
def list_jobs(services: ServicesDep, organization: str | None = None,
              classroom: str | None = None,
              assignment: str | None = None,
              user: str | None = Query(None, description="GitHub username"),
              status_: Literal["queued", "grading", "done", "error"] | None = Query(
                  None, alias="status"),
              limit: int = Query(100, ge=1, le=1000)) -> list[JobOut]:
    if organization is not None:
        organization = services.organizations.canonical(organization)
    return [job_out(j) for j in services.query_jobs.find(organization, classroom, assignment,
                                                         user, status_, limit)]


@jobs_router.get("/{job_id}", response_model=JobOut, summary="One grading job")
def get_job(services: ServicesDep, job_id: str) -> JobOut:
    return job_out(services.query_jobs.get(job_id))
