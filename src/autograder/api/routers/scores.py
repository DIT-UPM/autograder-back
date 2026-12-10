# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from fastapi import APIRouter, Depends

from ..auth import require_access
from ..dependencies import ServicesDep
from ..errors import ERROR_RESPONSES
from ..presenters import pending_score_out, saved_scores_out
from ..schemas import PendingScoreOut, SavedScoreOut
from ..tags import BASE_SCORES_ENDPOINT, SCORES_TAG

scores_router = APIRouter(prefix=BASE_SCORES_ENDPOINT, tags=[SCORES_TAG],
                          dependencies=[Depends(require_access)], responses=ERROR_RESPONSES)


@scores_router.get("/pending", response_model=list[PendingScoreOut],
                   summary="Scores not yet written to Classroom 50")
def pending(services: ServicesDep, organization: str | None = None) -> list[PendingScoreOut]:
    if organization is not None:
        organization = services.organizations.canonical(organization)
    return [pending_score_out(r) for r in services.save_scores.list_pending(organization)]


@scores_router.post("/save", response_model=list[SavedScoreOut],
                    summary="Write the pending scores to Classroom 50 now",
                    description="Every organization's. One commit per classroom, with `[skip ci]` "
                                "so that it does not trigger Classroom 50's publish-pages "
                                "workflow. One organization failing does not stop the others: "
                                "its scores stay pending and the error says which.")
def save(services: ServicesDep) -> list[SavedScoreOut]:
    return saved_scores_out(services.save_scores.execute())
