# SPDX-License-Identifier: AGPL-3.0-or-later
"""Interfaces the use cases depend on. Adapters in `infrastructure` implement them."""
from .classroom_platform import ClassroomPlatform
from .clock import Clock
from .code_host import CodeHost, PublishedResult
from .language_plugin import LanguagePlugin
from .sandbox import Sandbox, SandboxSession
from .stores import AssignmentStore, GradedCommitStore, JobStore, PendingScoreStore, Store
from .workspace import Workspace

__all__ = ["AssignmentStore", "ClassroomPlatform", "Clock", "CodeHost", "GradedCommitStore",
           "JobStore",
           "LanguagePlugin", "PendingScoreStore", "PublishedResult", "Sandbox", "SandboxSession",
           "Store", "Workspace"]
