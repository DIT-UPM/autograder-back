# SPDX-License-Identifier: AGPL-3.0-or-later
"""The database schema, created and upgraded on start-up, so a new or older database works.

Each entry of MIGRATIONS upgrades the schema by one version. Append only: never edit an entry
that has been released, add a new one."""
from __future__ import annotations

from typing import Any, cast

from psycopg_pool import ConnectionPool

MIGRATIONS = [
    """
    CREATE TABLE assignments (
        classroom        text NOT NULL,
        slug             text NOT NULL,
        template         text NOT NULL,
        ref              text NOT NULL DEFAULT 'main',
        grader_dir       text NOT NULL DEFAULT '.grader',
        publish_release  boolean NOT NULL DEFAULT true,
        save_score       boolean NOT NULL DEFAULT true,
        hidden_tests     jsonb,
        watch_enabled    boolean NOT NULL DEFAULT false,
        watch_interval   integer NOT NULL DEFAULT 120,
        last_watch_at    timestamptz,
        created_at       timestamptz NOT NULL DEFAULT now(),
        updated_at       timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY (classroom, slug)
    );
    CREATE TABLE watch_state (
        classroom  text NOT NULL,
        slug       text NOT NULL,
        repo       text NOT NULL,
        pushed_at  text NOT NULL,
        PRIMARY KEY (classroom, slug, repo),
        FOREIGN KEY (classroom, slug) REFERENCES assignments ON DELETE CASCADE
    );
    CREATE TABLE jobs (
        id           text PRIMARY KEY,
        classroom    text NOT NULL,
        slug         text NOT NULL,
        username     text NOT NULL,
        force        boolean NOT NULL DEFAULT false,
        until        text,
        source       text NOT NULL,
        status       text NOT NULL CHECK (status IN ('queued', 'grading', 'done', 'error')),
        created_at   timestamptz NOT NULL DEFAULT now(),
        started_at   timestamptz,
        finished_at  timestamptz,
        commit       text,
        points       integer,
        max_points   integer,
        late         boolean,
        release_url  text,
        outcome      text,
        summary      jsonb,
        error        text
    );
    -- At most one queued job per student and assignment: asking twice does not grade twice.
    CREATE UNIQUE INDEX jobs_one_queued ON jobs (classroom, slug, lower(username))
        WHERE status = 'queued';
    CREATE INDEX jobs_status_created ON jobs (status, created_at);
    CREATE INDEX jobs_assignment ON jobs (classroom, slug, created_at DESC);
    CREATE TABLE pending_scores (
        id               bigserial PRIMARY KEY,
        classroom        text NOT NULL,
        slug             text NOT NULL,
        owner            text NOT NULL,
        assignment_type  text NOT NULL,
        record           jsonb NOT NULL,
        force            boolean NOT NULL DEFAULT false,
        created_at       timestamptz NOT NULL DEFAULT now()
    );
    CREATE UNIQUE INDEX pending_scores_owner ON pending_scores (classroom, slug, lower(owner));
    """,
    # 2: the grader's own record of what it graded, which decides "already graded" (never the
    # Releases in the student's repository, which the student can forge).
    """
    CREATE TABLE graded_commits (
        repo         text NOT NULL,
        sha          text NOT NULL,
        fingerprint  text NOT NULL,
        classroom    text NOT NULL,
        slug         text NOT NULL,
        username     text NOT NULL,
        points       integer NOT NULL,
        max_points   integer NOT NULL,
        release_url  text,
        graded_at    timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY (repo, sha, fingerprint)
    );
    """,
    # 3: several organizations per deployment (one per subject), so the organization is part of
    # every key; web sessions, failed logins and the audit log. Nothing was in production, so
    # the tables keyed by classroom alone are recreated rather than converted: their rows are
    # dropped. graded_commits stays: its `repo` already includes the organization.
    """
    DROP TABLE watch_state;
    DROP TABLE assignments;
    DROP TABLE jobs;
    DROP TABLE pending_scores;
    CREATE TABLE assignments (
        organization     text NOT NULL,
        classroom        text NOT NULL,
        slug             text NOT NULL,
        template         text NOT NULL,
        ref              text NOT NULL DEFAULT 'main',
        grader_dir       text NOT NULL DEFAULT '.grader',
        publish_release  boolean NOT NULL DEFAULT true,
        save_score       boolean NOT NULL DEFAULT true,
        hidden_tests     jsonb,
        watch_enabled    boolean NOT NULL DEFAULT false,
        watch_interval   integer NOT NULL DEFAULT 120,
        last_watch_at    timestamptz,
        created_at       timestamptz NOT NULL DEFAULT now(),
        updated_at       timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY (organization, classroom, slug)
    );
    CREATE TABLE watch_state (
        organization  text NOT NULL,
        classroom     text NOT NULL,
        slug          text NOT NULL,
        repo          text NOT NULL,
        pushed_at     text NOT NULL,
        PRIMARY KEY (organization, classroom, slug, repo),
        FOREIGN KEY (organization, classroom, slug) REFERENCES assignments ON DELETE CASCADE
    );
    CREATE TABLE jobs (
        id            text PRIMARY KEY,
        organization  text NOT NULL,
        classroom     text NOT NULL,
        slug          text NOT NULL,
        username      text NOT NULL,
        force         boolean NOT NULL DEFAULT false,
        until         text,
        source        text NOT NULL,
        status        text NOT NULL CHECK (status IN ('queued', 'grading', 'done', 'error')),
        created_at    timestamptz NOT NULL DEFAULT now(),
        started_at    timestamptz,
        finished_at   timestamptz,
        commit        text,
        points        integer,
        max_points    integer,
        late          boolean,
        release_url   text,
        outcome       text,
        summary       jsonb,
        error         text
    );
    CREATE UNIQUE INDEX jobs_one_queued ON jobs (organization, classroom, slug, lower(username))
        WHERE status = 'queued';
    CREATE INDEX jobs_status_created ON jobs (status, created_at);
    CREATE INDEX jobs_assignment ON jobs (organization, classroom, slug, created_at DESC);
    CREATE TABLE pending_scores (
        id               bigserial PRIMARY KEY,
        organization     text NOT NULL,
        classroom        text NOT NULL,
        slug             text NOT NULL,
        owner            text NOT NULL,
        assignment_type  text NOT NULL,
        record           jsonb NOT NULL,
        force            boolean NOT NULL DEFAULT false,
        created_at       timestamptz NOT NULL DEFAULT now()
    );
    CREATE UNIQUE INDEX pending_scores_owner
        ON pending_scores (organization, classroom, slug, lower(owner));
    CREATE TABLE sessions (
        id_hash     text PRIMARY KEY,
        created_at  timestamptz NOT NULL,
        expires_at  timestamptz NOT NULL
    );
    CREATE TABLE failed_logins (
        client  text NOT NULL,
        at      timestamptz NOT NULL
    );
    CREATE INDEX failed_logins_client ON failed_logins (client, at);
    CREATE TABLE audit_log (
        id            bigserial PRIMARY KEY,
        at            timestamptz NOT NULL DEFAULT now(),
        action        text NOT NULL,
        organization  text NOT NULL,
        classroom     text NOT NULL,
        slug          text NOT NULL,
        details       jsonb NOT NULL DEFAULT '{}'
    );
    CREATE INDEX audit_log_organization ON audit_log (organization, at DESC);
    """,
]


def migrate(pool: ConnectionPool) -> int:
    """Brings the schema up to date. Returns the schema version."""
    with pool.connection() as conn, conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(4242)")  # one migrator at a time
        conn.execute("CREATE TABLE IF NOT EXISTS schema_version (version integer NOT NULL)")
        row = cast(dict[str, Any] | None,
                   conn.execute("SELECT version FROM schema_version").fetchone())
        version = row["version"] if row else 0
        if not row:
            conn.execute("INSERT INTO schema_version VALUES (0)")
        for i, sql in enumerate(MIGRATIONS[version:], start=version + 1):
            conn.execute(sql)
            conn.execute("UPDATE schema_version SET version = %s", (i,))
        return len(MIGRATIONS)
