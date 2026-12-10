# SPDX-License-Identifier: AGPL-3.0-or-later
"""Composition root: builds the adapters, wires them into the use cases, and creates the app.

The only module that knows every layer."""
from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

from fastapi import FastAPI
from psycopg_pool import ConnectionPool

from .api.app import create_api
from .application.ports import Sandbox
from .application.services import Services
from .application.use_cases.check_assignment import CheckAssignment
from .application.use_cases.enqueue_job import EnqueueJob
from .application.use_cases.grade_submission import GradeSubmission
from .application.use_cases.list_students import ListStudents
from .application.use_cases.manage_assignments import ManageAssignments
from .application.use_cases.manage_hidden_tests import ManageHiddenTests
from .application.use_cases.process_next_job import ProcessNextJob
from .application.use_cases.query_jobs import QueryJobs
from .application.use_cases.recover_interrupted_work import RecoverInterruptedWork
from .application.use_cases.request_grading import RequestGrading
from .application.use_cases.save_scores import SaveScores
from .application.use_cases.service_health import ServiceHealth
from .application.use_cases.sync_assignments import SyncAssignments
from .application.use_cases.watch_pushes import WatchPushes
from .infrastructure.background import BackgroundService
from .infrastructure.classroom50.platform import Classroom50Platform
from .infrastructure.docker.sandbox import DockerSandbox
from .infrastructure.filesystem.workspace import LocalWorkspace
from .infrastructure.github.client import GitHub
from .infrastructure.github.code_host import GitHubCodeHost
from .infrastructure.local.sandbox import LocalSandbox
from .infrastructure.postgres.assignments import PostgresAssignmentStore
from .infrastructure.postgres.connection import create_pool
from .infrastructure.postgres.jobs import PostgresJobStore
from .infrastructure.postgres.migrations import migrate
from .infrastructure.postgres.pending_scores import PostgresPendingScoreStore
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
                             docker=str(config.get("docker", "docker")))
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
    github: GitHub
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

    github = GitHub(settings.github_token, api=settings.github_api, web=settings.github_web)
    code_host = GitHubCodeHost(github, settings.organization, web=settings.github_web)
    platform = Classroom50Platform(github, settings.organization, settings.config_repo)
    workspace = LocalWorkspace(settings.work_dir, code_host)
    sandbox = create_sandbox(settings.sandbox)
    plugin = PythonPlugin()
    clock = SystemClock()

    check = CheckAssignment(platform, workspace, plugin)
    enqueue = EnqueueJob(jobs)
    grade = GradeSubmission(platform, code_host, workspace, sandbox, plugin, pending, clock)
    services = Services(
        assignments=ManageAssignments(assignments, check),
        sync_assignments=SyncAssignments(platform, assignments, check),
        hidden_tests=ManageHiddenTests(assignments, workspace, plugin),
        watch_pushes=WatchPushes(assignments, platform, enqueue),
        list_students=ListStudents(assignments, platform),
        enqueue_job=enqueue,
        request_grading=RequestGrading(assignments, platform, enqueue),
        grade_submission=grade,
        process_next_job=ProcessNextJob(jobs, assignments, grade),
        query_jobs=QueryJobs(jobs),
        save_scores=SaveScores(pending, platform),
        health=ServiceHealth(assignments, jobs, pending, sandbox),
        recover=RecoverInterruptedWork(jobs, sandbox),
    )
    background = BackgroundService(services, settings.workers, settings.save_every,
                                   settings.watch_tick)
    return Container(settings=settings, services=services, github=github, pool=pool,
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
    app.state.api_token = settings.api_token
    if getattr(app.state, "start_background", True):
        container.background.start()
    log.info("%s %s ready", SERVICE_NAME, VERSION)
    yield
    log.info("shutting down: finishing and saving pending scores")
    container.background.stop()
    container.close()


def create_app() -> FastAPI:
    return create_api(lifespan)
