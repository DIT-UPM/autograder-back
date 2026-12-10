# SPDX-License-Identifier: AGPL-3.0-or-later
from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Response, status

from ..auth import require_access
from ..dependencies import OrganizationDep, ServicesDep
from ..errors import ERROR_RESPONSES
from ..presenters import assignment_out, student_out, sync_item_out
from ..schemas import (
    AssignmentIn,
    AssignmentOut,
    HiddenTestsIn,
    HiddenTestsOut,
    StudentOut,
    SyncItemOut,
    SyncRequest,
    WatchIn,
)
from ..tags import ASSIGNMENT_ENDPOINT, ASSIGNMENTS_TAG, BASE_ASSIGNMENTS_ENDPOINT

assignments_router = APIRouter(tags=[ASSIGNMENTS_TAG], dependencies=[Depends(require_access)],
                               responses=ERROR_RESPONSES)

ITEM = ASSIGNMENT_ENDPOINT


@assignments_router.get(BASE_ASSIGNMENTS_ENDPOINT, response_model=list[AssignmentOut],
                        summary="List the organization's assignments graded by this service")
def list_assignments(services: ServicesDep, organization: OrganizationDep,
                     classroom: str | None = Query(None, description="Only this classroom.")
                     ) -> list[AssignmentOut]:
    return [assignment_out(a) for a in services.assignments.list_all(organization, classroom)]


@assignments_router.post(
    BASE_ASSIGNMENTS_ENDPOINT + "/sync", response_model=list[SyncItemOut],
    summary="Sync the assignments with Classroom 50",
    description="Reads the assignments declared in Classroom 50 and brings the service in line: "
                "adds the gradable ones it does not have (individual, with a template and with "
                "\"Do not use the built-in autograder\"), with watching off; updates those whose "
                "template or branch changed, keeping their hidden tests and watch settings; and "
                "reports the ones Classroom 50 no longer has, removing them only with "
                "`remove_missing`. Use `dry_run` to see the changes first.")
def sync_assignments(services: ServicesDep, organization: OrganizationDep,
                     body: SyncRequest) -> list[SyncItemOut]:
    items = services.sync_assignments.execute(organization, body.classroom, body.remove_missing,
                                              body.dry_run)
    return [sync_item_out(i) for i in items]


@assignments_router.get(ITEM, response_model=AssignmentOut, summary="Get an assignment")
def get_assignment(services: ServicesDep, organization: OrganizationDep, classroom: str,
        assignment: str) -> AssignmentOut:
    return assignment_out(services.assignments.get(organization, classroom, assignment))


@assignments_router.put(
    ITEM, response_model=AssignmentOut, summary="Add or update an assignment",
    description="`classroom` and `assignment` are the Classroom 50 slugs. Before saving, the "
                "service checks that the assignment exists in Classroom 50 and is individual, "
                "and that the template's tests load. It warns if the assignment still uses the "
                "Classroom 50 autograder (every push would spend Actions minutes). Watching and "
                "hidden tests are kept when the assignment is updated.")
def put_assignment(services: ServicesDep, organization: OrganizationDep, classroom: str,
        assignment: str,
                   body: AssignmentIn) -> AssignmentOut:
    saved, warnings = services.assignments.put(organization, classroom, assignment,
                                               body.template, body.ref, body.publish_release,
                                               body.save_score)
    return assignment_out(saved, warnings)


@assignments_router.delete(ITEM, status_code=status.HTTP_204_NO_CONTENT,
                           summary="Stop grading an assignment",
                           description="Removes it from this service, with its hidden tests and "
                                       "watch state. Its grading history and the scores already "
                                       "in Classroom 50 are kept.")
def delete_assignment(services: ServicesDep, organization: OrganizationDep, classroom: str,
        assignment: str) -> Response:
    services.assignments.delete(organization, classroom, assignment)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@assignments_router.put(
    ITEM + "/watch", response_model=AssignmentOut, summary="Turn push watching on or off",
    description="With watching on, every push of every student is graded automatically, "
                "checking for new pushes every `interval_seconds`. With it off, submissions are "
                "only graded when asked through `POST .../grade`.")
def set_watch(services: ServicesDep, organization: OrganizationDep, classroom: str,
        assignment: str,
              body: WatchIn) -> AssignmentOut:
    return assignment_out(services.watch_pushes.set_watch(
        organization, classroom, assignment, body.enabled, body.interval_seconds))


@assignments_router.post(ITEM + "/watch/run", summary="Check for new pushes now",
                         description="One watch round right now, even if watching is off. "
                                     "Returns how many submissions were queued.")
def run_watch(services: ServicesDep, organization: OrganizationDep, classroom: str,
        assignment: str) -> dict[str, int]:
    return {"queued": services.watch_pushes.run_now(organization, classroom, assignment)}


@assignments_router.get(ITEM + "/hidden-tests", response_model=HiddenTestsOut,
                        summary="Get the hidden tests")
def get_hidden_tests(services: ServicesDep, organization: OrganizationDep, classroom: str,
        assignment: str) -> HiddenTestsOut:
    tests, points = services.hidden_tests.get(organization, classroom, assignment)
    return HiddenTestsOut(tests=tests, points=points)


@assignments_router.put(
    ITEM + "/hidden-tests", response_model=HiddenTestsOut, summary="Replace the hidden tests",
    description="Tests only the grader runs. Students run the visible ones (`.grader/tests.json`)"
                " with `check.py`; the grader runs the visible ones and these. Already graded "
                "submissions are graded again on the next request, because the tests changed.")
def put_hidden_tests(services: ServicesDep, organization: OrganizationDep, classroom: str,
        assignment: str,
                     body: HiddenTestsIn) -> HiddenTestsOut:
    tests, points = services.hidden_tests.put(organization, classroom, assignment, body.tests)
    return HiddenTestsOut(tests=tests, points=points)


@assignments_router.delete(ITEM + "/hidden-tests", status_code=status.HTTP_204_NO_CONTENT,
                           summary="Remove the hidden tests")
def delete_hidden_tests(services: ServicesDep, organization: OrganizationDep, classroom: str,
        assignment: str) -> Response:
    services.hidden_tests.delete(organization, classroom, assignment)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@assignments_router.get(ITEM + "/students", response_model=list[StudentOut],
                        summary="Students who accepted the assignment",
                        description="From the student repositories in the organization, most "
                                    "recent push first.")
def list_students(services: ServicesDep, organization: OrganizationDep, classroom: str,
        assignment: str) -> list[StudentOut]:
    return [student_out(s)
            for s in services.list_students.execute(organization, classroom, assignment)]
