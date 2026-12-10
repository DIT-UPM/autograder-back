# SPDX-License-Identifier: AGPL-3.0-or-later
"""The organizations of the deployment, from its settings: each with its own token, and its own
Classroom 50 and GitHub adapters built with it. A request for one organization never uses
another's token."""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass

from ..application.errors import ExternalServiceError
from ..application.ports import ClassroomPlatform, CodeHost, Organizations, OrganizationStatus
from .classroom50.platform import Classroom50Platform
from .github.client import GitHub
from .github.code_host import GitHubCodeHost

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class OrganizationAdapters:
    platform: ClassroomPlatform
    code_host: CodeHost


class ConfiguredOrganizations(Organizations):
    def __init__(self, adapters: dict[str, OrganizationAdapters],
                 status_ttl: float = 300.0) -> None:
        self._adapters = dict(adapters)
        self.status_ttl = status_ttl
        self._status: dict[str, tuple[float, OrganizationStatus]] = {}
        self._lock = threading.Lock()

    @classmethod
    def from_tokens(cls, tokens: dict[str, str], api: str, web: str,
                    config_repo: str = "classroom50") -> ConfiguredOrganizations:
        adapters = {}
        for name, token in tokens.items():
            gh = GitHub(token, api=api, web=web)
            adapters[name] = OrganizationAdapters(
                platform=Classroom50Platform(gh, name, config_repo),
                code_host=GitHubCodeHost(gh, name, web=web))
        return cls(adapters)

    def names(self) -> list[str]:
        return list(self._adapters)

    def _get(self, organization: str) -> OrganizationAdapters:
        return self._adapters[self.canonical(organization)]

    def platform(self, organization: str) -> ClassroomPlatform:
        return self._get(organization).platform

    def code_host(self, organization: str) -> CodeHost:
        return self._get(organization).code_host

    def status(self, organization: str, refresh: bool = False) -> OrganizationStatus:
        name = self.canonical(organization)
        with self._lock:
            cached = self._status.get(name)
        if cached and not refresh and time.monotonic() - cached[0] < self.status_ttl:
            return cached[1]
        try:
            self._adapters[name].platform.check_access()
            status = OrganizationStatus(name=name, ok=True)
        except ExternalServiceError as exc:
            status = OrganizationStatus(name=name, ok=False, error=exc.message)
        if not status.ok and (cached is None or cached[1].ok is not False):
            log.error("%s cannot be reached with its token: %s", name, status.error)
        with self._lock:
            self._status[name] = (time.monotonic(), status)
        return status
