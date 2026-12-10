# SPDX-License-Identifier: AGPL-3.0-or-later
"""Composition root: builds the adapters, wires them into the use cases, and creates the app.

The only module that knows every layer."""
from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import timedelta

from fastapi import FastAPI
from psycopg_pool import ConnectionPool

from .api.app import create_api
from .application.ports import Sandbox
from .application.services import Services, build_services
from .infrastructure.background import BackgroundService
from .infrastructure.docker.sandbox import DockerSandbox
from .infrastructure.filesystem.workspace import LocalWorkspace
from .infrastructure.local.sandbox import LocalSandbox
from .infrastructure.organizations import ConfiguredOrganizations
from .infrastructure.postgres.assignments import PostgresAssignmentStore
from .infrastructure.postgres.audit_log import PostgresAuditLog
from .infrastructure.postgres.connection import create_pool
from .infrastructure.postgres.graded_commits import PostgresGradedCommitStore
from .infrastructure.postgres.jobs import PostgresJobStore
from .infrastructure.postgres.migrations import migrate
from .infrastructure.postgres.pending_scores import PostgresPendingScoreStore
from .infrastructure.postgres.sessions import PostgresSessionStore
from .infrastructure.python.plugin import PythonPlugin
from .infrastructure.settings import ConfigError, Settings
from .infrastructure.system_clock import SystemClock
from .version import SERVICE_NAME, VERSION

log = logging.getLogger(SERVICE_NAME)


def create_sandbox(config: dict[str, object]) -> Sandbox:
    kind = config.get("type", "docker")
    if kind == "docker":
        return DockerSandbox(image=str(config.get("image", "grader-sandbox:3.12")),
                             memory=str(config.get("memory", "256m")),
                             cpus=str(config.get("cpus", "1")),
                             processes=int(str(config.get("processes", 128))),
                             docker=str(config.get("docker", "docker")),
                             disk=str(config.get("disk", "100m")))
    if kind == "local":
        python = config.get("python")
        return LocalSandbox(insecure=bool(config.get("insecure")),
                            python=str(python) if python else None)
    raise ConfigError(f"unknown sandbox type: {kind}")


@dataclass
class Container:
    """Everything the service is made of, built once at start-up."""
    settings: Settings
    services: Services
    organizations: ConfiguredOrganizations
    pool: ConnectionPool
    assignments: PostgresAssignmentStore
    jobs: PostgresJobStore
    pending_scores: PostgresPendingScoreStore
    background: BackgroundService

    def close(self) -> None:
        self.pool.close()


def build_container(settings: Settings) -> Container:
    settings.work_dir.mkdir(parents=True, exist_ok=True)
    pool = create_pool(settings.database_url)
    assignments = PostgresAssignmentStore(pool)
    jobs = PostgresJobStore(pool)
    pending = PostgresPendingScoreStore(pool)
    graded = PostgresGradedCommitStore(pool)

    organizations = ConfiguredOrganizations.from_tokens(
        settings.organizations, api=settings.github_api, web=settings.github_web,
        config_repo=settings.config_repo)
    workspace = LocalWorkspace(settings.work_dir, organizations,
                               max_bytes=settings.max_submission_bytes)
    sandbox = create_sandbox(settings.sandbox)
    plugin = PythonPlugin()
    clock = SystemClock()

    services = build_services(organizations=organizations, workspace=workspace,
                              sandbox=sandbox, plugin=plugin, assignments=assignments, jobs=jobs,
                              pending_scores=pending, graded=graded,
                              sessions=PostgresSessionStore(pool), audit=PostgresAuditLog(pool),
                              clock=clock, admin_secret=settings.api_token,
                              session_ttl=timedelta(hours=settings.session_hours))
    background = BackgroundService(services, settings.workers, settings.save_every,
                                   settings.watch_tick)
    return Container(settings=settings, services=services, organizations=organizations,
                     pool=pool,
                     assignments=assignments, jobs=jobs, pending_scores=pending,
                     background=background)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = getattr(app.state, "settings", None) or Settings.from_env()
    app.state.settings = settings
    container = build_container(settings)
    version = migrate(container.pool)
    log.info("database schema at version %d", version)
    app.state.container = container
    app.state.services = container.services
    app.state.cookie_secure = settings.cookie_secure
    for status in container.services.organizations.execute(refresh=True):
        if status.ok:
            log.info("organization %s: reachable", status.name)
        else:
            log.error("organization %s: NOT reachable with its token: %s", status.name,
                      status.error)
    if getattr(app.state, "start_background", True):
        container.background.start()
    log.info("%s %s ready", SERVICE_NAME, VERSION)
    yield
    log.info("shutting down: finishing and saving pending scores")
    container.background.stop()
    container.close()


def create_app() -> FastAPI:
    return create_api(lifespan)
