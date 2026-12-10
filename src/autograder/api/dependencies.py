# SPDX-License-Identifier: AGPL-3.0-or-later
"""How endpoints reach the use cases: the composition root puts them in `app.state.services`."""
from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from ..application.services import Services


def get_services(request: Request) -> Services:
    services: Services = request.app.state.services
    return services


ServicesDep = Annotated[Services, Depends(get_services)]
