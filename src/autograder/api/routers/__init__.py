# SPDX-License-Identifier: AGPL-3.0-or-later
from .assignments import assignments_router
from .default import default_router
from .grading import grading_router
from .jobs import jobs_router
from .scores import scores_router

__all__ = ["assignments_router", "default_router", "grading_router", "jobs_router",
           "scores_router"]
