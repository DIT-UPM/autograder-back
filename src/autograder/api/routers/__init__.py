# SPDX-License-Identifier: AGPL-3.0-or-later
from .assignments import assignments_router
from .audit import audit_router
from .default import default_router
from .grading import grading_router
from .jobs import jobs_router
from .organizations import organizations_router
from .scores import scores_router
from .session import session_router

__all__ = ["assignments_router", "audit_router", "default_router", "grading_router",
           "jobs_router", "organizations_router", "scores_router", "session_router"]
