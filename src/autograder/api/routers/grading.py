# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from fastapi import APIRouter, Depends, status

from ..auth import require_access
from ..dependencies import OrganizationDep, ServicesDep
from ..errors import ERROR_RESPONSES
from ..presenters import grade_response
from ..schemas import GradeRequest, GradeResponse
from ..tags import GRADING_ENDPOINT, GRADING_TAG

grading_router = APIRouter(tags=[GRADING_TAG], dependencies=[Depends(require_access)],
                           responses=ERROR_RESPONSES)


@grading_router.post(
    GRADING_ENDPOINT, response_model=GradeResponse, status_code=status.HTTP_202_ACCEPTED,
    summary="Grade submissions",
    description="Queues one job per student and returns at once; follow them with `GET /jobs`. "
                "A commit already graded with the same tests is not graded again (the job ends "
                "as `already graded`) unless `force` is set, which also goes to the audit log. "
                "Scores are written to Classroom 50 in batches; `POST /scores/save` writes them "
                "right away.")
def grade(services: ServicesDep, organization: OrganizationDep, classroom: str,
          assignment: str, body: GradeRequest) -> GradeResponse:
    until = body.until.strftime("%Y-%m-%dT%H:%M:%SZ") if body.until else None
    return grade_response(services.request_grading.execute(
        organization, classroom, assignment, body.students, until=until, force=body.force))
