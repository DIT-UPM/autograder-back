# AGENTS.md: autograder-back

Rules for anyone changing this repository, people and coding agents alike. They come from the
project plan; when the plan and the code disagree, stop and ask the maintainer instead of
improvising.

## What this is

The back end of the DIT-UPM autograder: a FastAPI service that reads the assignments declared in
Classroom 50, grades each student's repository in a throw-away Docker container without network,
publishes the result as a Release in the student's repository, and writes the score to
Classroom 50's `scores.json` as a teacher's manual score, in batched `[skip ci]` commits. All state
is in PostgreSQL.

Each teacher or teaching team runs their own deployment. One deployment serves several subjects,
each a GitHub organization with its own Classroom 50, reached only with that organization's own
token. Assignments, jobs and scores are keyed by organization, classroom and slug.

It also holds the student-side files (`engine.py`, `check.py`) copied into every assignment, and
the Python sandbox image.

Related repositories (all public, in the `DIT-UPM` organization):

- `Autograder`: the deployment stack (`docker-compose.yml`, `.env.example`, scripts) and the docs
  (deployment, teacher guide, security, architecture, extending, end-to-end test).
- `autograder-front`: the web application (React + TypeScript). It talks to this service only
  through its HTTP API; its API types are generated from this service's `/openapi.json`.
- `autograder-template-graded-exercise-python`: the example assignment and the template every
  assignment starts from. Its `engine.py` and `check.py` are copies of the ones here.

## Language

English for everything: code, identifiers, comments, docs, commit messages, API messages and the
Release text. Assignments written by teachers may use any language; that is data, not code.

## Architecture

Python 3.12, FastAPI, PostgreSQL, Docker. Clean architecture (ports and adapters), with this
dependency rule, enforced with `import-linter`:

```
domain  <-  application  <-  infrastructure, api
```

Inner layers never import outer ones. Layout:

| Folder (`src/autograder/`) | What goes there |
|---|---|
| `domain/` | Entities and value objects. Pure: no I/O, no framework imports. |
| `application/ports/` | Interfaces the use cases depend on: `Organizations` (each organization's `ClassroomPlatform` and `CodeHost`), `Workspace`, `Sandbox`, `LanguagePlugin`, one `Store` per aggregate (with `SessionStore` and `AuditLog`), `Clock`. |
| `application/use_cases/` | One module per use case. Ports arrive through the constructor. |
| `application/errors.py`, `messages.py`, `services.py` | Error codes; the student-facing message catalog; `build_services`, which wires use cases to ports. |
| `infrastructure/` | Adapters implementing the ports: `classroom50/`, `github/`, `filesystem/`, `docker/`, `local/`, `python/`, `postgres/`; settings and the background workers. |
| `api/` | FastAPI routers, DTO schemas, presenters (domain to DTO), auth dependencies, error mapping. |
| `student/` | `engine.py` and `check.py`, the files copied into assignments. |
| `bootstrap.py` | Composition root: builds the adapters and wires them into the use cases. `main.py` is the entry point. |

The contracts are in `pyproject.toml` (`[tool.importlinter]`); `lint-imports` checks them.

- No use case imports an adapter. The API never returns domain objects: presenters build DTOs.
- API errors are `{"code": "...", "message": "...", "params": {...}}`, so the front end can
  translate them by `code`.
- All student-facing text the service generates (the Release body) lives in one message catalog
  module.
- Endpoints are synchronous (`def`). One process: the background workers live in the API process.
- All state goes in PostgreSQL, never in files or memory. Migrations are append only: add a new one,
  never edit one that exists.
- Anything that writes to the `classroom50` repository puts `[skip ci]` in the commit message and
  batches writes.

## Security invariants

The source code is public and the grade must stay trustworthy anyway. No change may weaken these,
and each has tests (`tests/security/`, one test per attack). Details, threat model, the map from
each invariant to its tests and residual risks: `docs/security.md` in `Autograder` (update it in
the same release as any change to the attacks, their tests or the limits).

1. What decides a score never comes from the student's repository. Tests, test helpers,
   configuration and protected files come from the template or the database.
2. The expected results of hidden tests never enter the sandbox. The verdict is computed outside
   the container.
3. Nothing in the student repository can change how a test runs: no configuration files, plugins,
   `conftest.py`, or modules that shadow ones the harness imports.
4. Hidden tests are never revealed: their input, expected output and the student's output appear
   nowhere students can see (Release, `result.json`).
5. The state of record is the database, never anything a student can write (Releases, tags,
   commit dates).
6. Student code runs only in the sandbox, with bounded CPU, memory, processes, disk, output and
   time. `LocalSandbox` exists only for development and tests, behind `SANDBOX_INSECURE=true`.
7. No secrets in the repository. Secrets only in the deployment's `.env` or secret files: never in
   the database, logs, errors or API responses, and each organization only with its own token.

## Student-side files

`src/autograder/student/engine.py` and `check.py` are copied into every assignment.

- Standard library only, Python 3.9 compatible, self-contained.
- Their public names (`load_tests`, `evaluate`, `local_runner`, `explain_difference`,
  `TestResult`, ...) cannot change: students already have copies that are never updated.
- `engine.py` must be byte-for-byte identical in every copy (the example assignment fixture
  included; a unit test checks it). After changing it, bump `ENGINE_VERSION`.
- They pass ruff (with a Python 3.9 target) and strict mypy like everything else. Change them
  here first, then copy them to the example assignment fixture.
- `engine.py` is also the harness inside the sandbox (`python -I -X utf8 .grader/engine.py
  pytest|call`); the grader always puts its own copy there, over the template's.
- They are MIT-licensed (`SPDX-License-Identifier: MIT`). Never move AGPL code into them.

## Licensing

Every other source file carries `# SPDX-License-Identifier: AGPL-3.0-or-later` as its first line
(after a shebang, if any). New files too. See `NOTICE`.

## Tests

- Tests pass before every commit.
- Every security fix comes with the test of its attack, written first and seen failing.
- Unit tests (`tests/unit/`) use no network and no database: use cases are tested with the
  in-memory fakes of every port in `tests/unit/fakes.py`. Integration tests (`tests/integration/`)
  run the real adapters against a fake GitHub (`tests/fake_github.py`) and PostgreSQL.
- Tests that need Docker are in `tests/security/docker/` (marker `docker`); they run when
  `SANDBOX_TEST_IMAGE` names a sandbox image, and in CI where Docker is available.

## Material

No secrets and no real course material, ever: no real tests, hidden tests or solutions of any
course. Example material comes only from the example assignment
(`tests/fixtures/template_graded_exercise/`) or is synthetic.

## Git

- One branch and one pull request per task. Never push to `main` directly.
- Conventional commit messages (`feat: ...`, `fix: ...`, `test: ...`, `docs: ...`, `chore: ...`).
- Never force-push, rewrite history, delete branches or change repository settings without the
  maintainer's explicit approval.

## Running

Python 3.12. The integration and API tests need a throw-away PostgreSQL (they wipe it on every
test); without `TEST_DATABASE_URL` only the unit tests run.

```bash
docker run -d --rm --name grader-test-db -p 5433:5432 -e POSTGRES_PASSWORD=test postgres:16
pip install -e '.[dev]'
TEST_DATABASE_URL=postgresql://postgres:test@localhost:5433/postgres pytest
ruff check . && mypy && lint-imports        # all must pass before every commit
```

Images:

```bash
docker build -t autograder-back .
docker build -t grader-sandbox:3.12 sandbox/python
```

CI (`.github/workflows/ci.yml`) runs all of the above on every pull request, with Docker and the
Classroom 50 schemas; a skipped test fails it. `publish.yml` publishes both images to GHCR on
every push to `main` (`latest`, `sha-<commit>`), so merging a pull request publishes; a tag
`v<version>` matching `pyproject.toml` publishes `<version>` and a Release with the student-side
files: tag only with the maintainer's approval. In workflows, pin actions by commit SHA, start from
`permissions: {}`, and never interpolate `${{ }}` expressions straight into `run:` scripts (pass
them through `env:`). Details in `CONTRIBUTING.md`.
