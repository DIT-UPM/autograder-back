# SPDX-License-Identifier: AGPL-3.0-or-later
"""Service settings, read from environment variables (see `.env.example` in DIT-UPM/Autograder).

Only infrastructure lives here. Which assignments are graded, their hidden tests and whether pushes
are watched are stored in PostgreSQL and managed through the API, so that the whole state of the
service travels with the database volume.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class ConfigError(ValueError):
    pass


def _int(name: str, default: int) -> int:
    value = os.environ.get(name, "")
    try:
        return int(value) if value else default
    except ValueError:
        raise ConfigError(f"{name} must be an integer, not {value!r}") from None


def token_variable(organization: str) -> str:
    """`GITHUB_TOKEN_<ORG>`: the name upper-cased, every other character as `_`."""
    return "GITHUB_TOKEN_" + re.sub(r"[^A-Z0-9]", "_", organization.upper())


def read_organizations(environ: dict[str, str] | os._Environ[str]) -> dict[str, str]:
    """{organization: token} from `GITHUB_ORGANIZATIONS` (comma-separated), each with its own
    `GITHUB_TOKEN_<ORG>` or, failing that, `GITHUB_TOKEN`."""
    names = [n.strip() for n in environ.get("GITHUB_ORGANIZATIONS", "").split(",") if n.strip()]
    if not names:
        raise ConfigError("GITHUB_ORGANIZATIONS is empty: name at least one organization")
    tokens: dict[str, str] = {}
    for name in names:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*", name):
            raise ConfigError(f"{name!r} is not a GitHub organization name")
        if name.lower() in (n.lower() for n in tokens):
            raise ConfigError(f"organization {name} is listed twice")
        variable = token_variable(name)
        token = environ.get(variable) or environ.get("GITHUB_TOKEN", "")
        if not token:
            raise ConfigError(f"no token for {name}: set {variable} or GITHUB_TOKEN")
        tokens[name] = token
    return tokens


@dataclass
class Settings:
    # Secrets are left out of repr, so that they never reach a log or a traceback.
    organizations: dict[str, str] = field(repr=False)     # {organization: GitHub token}
    api_token: str = field(repr=False)
    database_url: str = field(repr=False)
    config_repo: str = "classroom50"
    github_api: str = "https://api.github.com"
    github_web: str = "https://github.com"
    work_dir: Path = Path("/var/lib/grader")
    workers: int = 2
    save_every: int = 60          # seconds between score writes to Classroom 50
    watch_tick: int = 15          # seconds between checks of which watched assignments are due
    sandbox: dict[str, Any] = field(default_factory=lambda: {"type": "docker"})
    max_submission_bytes: int = 50 * 1024 * 1024   # of a repository, compressed or extracted
    session_hours: int = 12
    cookie_secure: bool = True    # the session cookie only travels over HTTPS

    @classmethod
    def from_env(cls) -> Settings:
        missing = [v for v in ("GITHUB_ORGANIZATIONS", "GRADER_API_TOKEN", "DATABASE_URL")
                   if not os.environ.get(v)]
        if missing:
            raise ConfigError(f"missing environment variables: {', '.join(missing)}")
        return cls(
            organizations=read_organizations(os.environ),
            api_token=os.environ["GRADER_API_TOKEN"],
            database_url=os.environ["DATABASE_URL"],
            config_repo=os.environ.get("CLASSROOM50_CONFIG_REPO", "classroom50"),
            github_api=os.environ.get("GITHUB_API", "https://api.github.com"),
            github_web=os.environ.get("GITHUB_WEB", "https://github.com"),
            work_dir=Path(os.environ.get("GRADER_WORK_DIR", "/var/lib/grader")),
            workers=_int("GRADER_WORKERS", 2),
            save_every=_int("GRADER_SAVE_EVERY", 60),
            watch_tick=_int("GRADER_WATCH_TICK", 15),
            max_submission_bytes=_int("SUBMISSION_MAX_MB", 50) * 1024 * 1024,
            session_hours=_int("SESSION_HOURS", 12),
            cookie_secure=os.environ.get("SESSION_COOKIE_SECURE", "true").lower()
            not in ("0", "false", "no"),
            sandbox={
                "type": os.environ.get("SANDBOX_TYPE", "docker"),
                "image": os.environ.get("SANDBOX_IMAGE", "grader-sandbox:3.12"),
                "memory": os.environ.get("SANDBOX_MEMORY", "256m"),
                "cpus": os.environ.get("SANDBOX_CPUS", "1"),
                "processes": _int("SANDBOX_PROCESSES", 128),
                "disk": os.environ.get("SANDBOX_DISK", "100m"),
                "insecure": os.environ.get("SANDBOX_INSECURE", "").lower() in ("1", "true", "yes"),
            },
        )
