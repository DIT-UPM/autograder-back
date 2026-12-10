# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from ..auth import require_access
from ..dependencies import OrganizationDep, ServicesDep
from ..errors import ERROR_RESPONSES
from ..presenters import organization_out
from ..schemas import OrganizationOut
from ..tags import BASE_ORGANIZATIONS_ENDPOINT, ORGANIZATIONS_TAG

organizations_router = APIRouter(prefix=BASE_ORGANIZATIONS_ENDPOINT, tags=[ORGANIZATIONS_TAG],
                                 dependencies=[Depends(require_access)],
                                 responses=ERROR_RESPONSES)


@organizations_router.get(
    "", response_model=list[OrganizationOut], summary="The organizations this deployment serves",
    description="One per subject, from the deployment's settings (`GITHUB_ORGANIZATIONS`). "
                "Whether each token works is checked every few minutes; `refresh` checks now.")
def list_organizations(services: ServicesDep,
                       refresh: bool = Query(False, description="Check the tokens now.")
                       ) -> list[OrganizationOut]:
    return [organization_out(s) for s in services.organizations.execute(refresh)]


@organizations_router.get("/{organization}/classrooms", response_model=list[str],
                          summary="Classrooms declared in the organization's Classroom 50")
def list_classrooms(services: ServicesDep, organization: OrganizationDep) -> list[str]:
    return services.organizations.classrooms(organization)
