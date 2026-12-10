# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from ..auth import require_access
from ..dependencies import ServicesDep
from ..errors import ERROR_RESPONSES
from ..presenters import audit_entry_out
from ..schemas import AuditEntryOut
from ..tags import AUDIT_TAG, BASE_AUDIT_ENDPOINT

audit_router = APIRouter(prefix=BASE_AUDIT_ENDPOINT, tags=[AUDIT_TAG],
                         dependencies=[Depends(require_access)], responses=ERROR_RESPONSES)


@audit_router.get("", response_model=list[AuditEntryOut], summary="Sensitive actions, newest first")
def list_audit(services: ServicesDep, organization: str | None = None,
               limit: int = Query(100, ge=1, le=1000)) -> list[AuditEntryOut]:
    if organization is not None:
        organization = services.organizations.canonical(organization)
    return [audit_entry_out(e) for e in services.audit.find(organization, limit)]
