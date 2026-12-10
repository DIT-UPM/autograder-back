# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from fastapi import APIRouter, Depends

from ..auth import require_token
from ..dependencies import ServicesDep
from ..errors import ERROR_RESPONSES
from ..presenters import pending_score_out, saved_scores_out
from ..schemas import PendingScoreOut, SavedScoreOut
from ..tags import BASE_SCORES_ENDPOINT, SCORES_TAG

scores_router = APIRouter(prefix=BASE_SCORES_ENDPOINT, tags=[SCORES_TAG],
                          dependencies=[Depends(require_token)], responses=ERROR_RESPONSES)


@scores_router.get("/pending", response_model=list[PendingScoreOut],
                   summary="Scores not yet written to Classroom 50")
def pending(services: ServicesDep) -> list[PendingScoreOut]:
    return [pending_score_out(r) for r in services.save_scores.list_pending()]


@scores_router.post("/save", response_model=list[SavedScoreOut],
                    summary="Write the pending scores to Classroom 50 now",
                    description="One commit per classroom, with `[skip ci]` so that it does not "
                                "trigger Classroom 50's publish-pages workflow.")
def save(services: ServicesDep) -> list[SavedScoreOut]:
    return saved_scores_out(services.save_scores.execute())
