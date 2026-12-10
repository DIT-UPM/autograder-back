# SPDX-License-Identifier: AGPL-3.0-or-later
"""The organizations the deployment serves: one per subject, each with its own classroom
platform and its own access to the code host."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from ..errors import OrganizationNotFound
from .classroom_platform import ClassroomPlatform
from .code_host import CodeHost


@dataclass(frozen=True)
class OrganizationStatus:
    name: str
    ok: bool | None           # None: not checked yet
    error: str = ""           # why it failed; never a credential


class Organizations(ABC):
    @abstractmethod
    def names(self) -> list[str]:
        """The organizations, as configured."""

    @abstractmethod
    def platform(self, organization: str) -> ClassroomPlatform:
        """Raises `OrganizationNotFound`."""

    @abstractmethod
    def code_host(self, organization: str) -> CodeHost:
        """Raises `OrganizationNotFound`."""

    @abstractmethod
    def status(self, organization: str, refresh: bool = False) -> OrganizationStatus:
        """Whether the organization can be reached with its credentials. Checked at most every
        few minutes unless `refresh`."""

    def canonical(self, organization: str) -> str:
        """The configured name of an organization; GitHub names ignore case. Raises
        `OrganizationNotFound`."""
        for name in self.names():
            if name.lower() == organization.lower():
                return name
        raise OrganizationNotFound(f"organization {organization} is not served here",
                                   organization=organization)
