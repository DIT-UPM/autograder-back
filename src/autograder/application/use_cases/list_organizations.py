# SPDX-License-Identifier: AGPL-3.0-or-later
"""The organizations this deployment serves, their state and their classrooms."""
from __future__ import annotations

from ..ports import Organizations, OrganizationStatus


class ListOrganizations:
    def __init__(self, organizations: Organizations) -> None:
        self.organizations = organizations

    def execute(self, refresh: bool = False) -> list[OrganizationStatus]:
        """Each organization and whether its access works. `refresh` checks again now."""
        return [self.organizations.status(n, refresh) for n in self.organizations.names()]

    def canonical(self, organization: str) -> str:
        """The configured name. Raises `OrganizationNotFound`."""
        return self.organizations.canonical(organization)

    def classrooms(self, organization: str) -> list[str]:
        """The classrooms the organization's platform declares."""
        return self.organizations.platform(organization).list_classrooms()
