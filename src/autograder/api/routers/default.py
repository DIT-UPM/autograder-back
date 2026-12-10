# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from fastapi import APIRouter

from ...version import SERVICE_NAME, VERSION
from ..dependencies import ServicesDep
from ..presenters import health_out
from ..schemas import HealthOut
from ..tags import DEFAULT_ENDPOINT, DEFAULT_TAG, HEALTH_ENDPOINT

default_router = APIRouter(tags=[DEFAULT_TAG])


@default_router.get(DEFAULT_ENDPOINT, summary="Service information")
def root() -> dict[str, str]:
    return {"service": SERVICE_NAME, "version": VERSION, "docs": "/docs"}


@default_router.get(HEALTH_ENDPOINT, response_model=HealthOut, summary="Service health",
                    description="Does not need the API token.")
def health(services: ServicesDep) -> HealthOut:
    return health_out(services.health.execute())
