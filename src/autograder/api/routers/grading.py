# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from fastapi import APIRouter, Depends, status

from ..auth import require_token
from ..dependencies import ServicesDep
from ..errors import ERROR_RESPONSES
from ..presenters import grade_response
from ..schemas import GradeRequest, GradeResponse
from ..tags import BASE_GRADING_ENDPOINT, GRADING_TAG

grading_router = APIRouter(prefix=BASE_GRADING_ENDPOINT, tags=[GRADING_TAG],
                           dependencies=[Depends(require_token)], responses=ERROR_RESPONSES)


@grading_router.post(
    "", response_model=GradeResponse, status_code=status.HTTP_202_ACCEPTED,
    summary="Grade submissions",
    description="Queues one job per student and returns at once; follow them with `GET /jobs`. "
                "A commit already graded with the same tests is not graded again (the job ends "
                "as `already graded`) unless `force` is set. Scores are written to Classroom 50 "
                "in batches; `POST /scores/save` writes them right away.")
def grade(services: ServicesDep, body: GradeRequest) -> GradeResponse:
    until = body.until.strftime("%Y-%m-%dT%H:%M:%SZ") if body.until else None
    return grade_response(services.request_grading.execute(
        body.classroom, body.assignment, body.students, until=until, force=body.force))
