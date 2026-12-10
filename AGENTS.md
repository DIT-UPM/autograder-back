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

Inner layers never import outer ones. Target layout (being introduced in Phase 1 of the plan; until
then the code is in `code/src/` with the older `modules/`, `providers/`, `routers/` layout):

| Folder (`src/autograder/`) | What goes there |
|---|---|
| `domain/` | Entities and value objects. Pure: no I/O, no framework imports. |
| `application/ports/` | Interfaces the use cases depend on: `ClassroomPlatform`, `CodeHost`, `Sandbox`, `LanguagePlugin`, one `Store` per aggregate, `Clock`. |
| `application/use_cases/` | One module per use case. Ports arrive through the constructor. |
| `infrastructure/` | Adapters implementing the ports: `classroom50/`, `github/`, `docker/`, `python/`, `postgres/`. |
| `api/` | FastAPI routers, DTO schemas, presenters (domain to DTO), auth dependencies, error mapping. |
| `student/` | `engine.py` and `check.py`, the files copied into assignments. |
| `bootstrap.py` | Composition root: builds the adapters and wires them into the use cases. |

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
and each has tests (`tests/security/`, one test per attack). Details, threat model and residual
risks: `docs/security.md` in `Autograder`.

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
7. No secrets in the repository. Secrets only in the deployment's `.env` or secret files.

## Student-side files

`engine.py` (today `code/src/modules/engine.py`) and `check.py` are copied into every assignment.

- Standard library only, Python 3.9 compatible, self-contained.
- Their public names (`load_tests`, `evaluate`, `local_runner`, `explain_difference`,
  `TestResult`, ...) cannot change: students already have copies that are never updated.
- `engine.py` must be byte-for-byte identical in every copy (the example assignment fixture
  included). After changing it, bump `ENGINE_VERSION`.
- They are MIT-licensed (`SPDX-License-Identifier: MIT`). Never move AGPL code into them.

## Licensing

Every other source file carries `# SPDX-License-Identifier: AGPL-3.0-or-later` as its first line
(after a shebang, if any). New files too. See `NOTICE`.

## Tests

- Tests pass before every commit.
- Every security fix comes with the test of its attack, written first and seen failing.
- Unit tests use no network. GitHub is faked (`tests/fake_github.py`); use cases are tested with
  in-memory fakes of every port.
- Tests that need Docker are marked, and run in CI where Docker is available.

## Material

No secrets and no real course material, ever: no real tests, hidden tests or solutions of any
course. Example material comes only from the example assignment
(`code/tests/fixtures/template_graded_exercise/`) or is synthetic.

## Git

- One branch and one pull request per task. Never push to `main` directly.
- Conventional commit messages (`feat: ...`, `fix: ...`, `test: ...`, `docs: ...`, `chore: ...`).
- Never force-push, rewrite history, delete branches or change repository settings without the
  maintainer's explicit approval.

## Running

The tests need a throw-away PostgreSQL (they wipe it on every test). Without
`TEST_DATABASE_URL` only the engine tests run.

```bash
docker run -d --rm --name grader-test-db -p 5433:5432 -e POSTGRES_PASSWORD=test postgres:16
pip install -r requirements-dev.txt          # Python 3.12
cd code
TEST_DATABASE_URL=postgresql://postgres:test@localhost:5433/postgres pytest
```

Images:

```bash
docker build -t autograder-back .
docker build -t grader-sandbox:3.12 sandbox
```

Linters and type checking (`ruff`, `mypy`, `import-linter`, configured in `pyproject.toml`) arrive
in Phase 1; once they exist, they pass before every commit.
