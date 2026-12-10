# SPDX-License-Identifier: AGPL-3.0-or-later
"""How endpoints reach the use cases: the composition root puts them in `app.state.services`."""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Path, Request

from ..application.services import Services


def get_services(request: Request) -> Services:
    services: Services = request.app.state.services
    return services


ServicesDep = Annotated[Services, Depends(get_services)]


def get_organization(
        services: ServicesDep,
        organization: Annotated[str, Path(description="A GitHub organization this deployment "
                                                      "serves (`GET /organizations`).",
                                          examples=["my-subject-2026"])]) -> str:
    """The organization of the path, as configured. `organization_not_found` if it is not one
    this deployment serves."""
    return services.organizations.canonical(organization)


OrganizationDep = Annotated[str, Depends(get_organization)]
