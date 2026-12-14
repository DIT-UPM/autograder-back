# Contributing to autograder-back

The rules for working on this repository, for people and coding agents alike, are in
[`AGENTS.md`](AGENTS.md). This file adds the details of the current code. Everything in this
repository is in English and public: never add real course tests, solutions or secrets.

This repository is one of four that have to stay consistent with each other:

| Repository | What it is |
|---|---|
| `autograder-back` | The API service, the student-side engine and the sandbox image (this repository). |
| `autograder-front` | The web application. |
| `Autograder` | The deployment stack and the documentation. |
| `autograder-template-graded-exercise-python` | The example assignment, and the template every new assignment starts from. |

Assignments written by teachers may use any language for what students read (statement, exercise
headers, test names). Classroom 50 slugs and organization names are data, not prose: do not
translate them.

## The engine is shared

`src/autograder/student/engine.py` is copied into every assignment as `.grader/engine.py`, so that
students run exactly the same code with `check.py`. It must be byte-for-byte identical everywhere.

- Change it only here, never in an assignment repository.
- Keep it self-contained: standard library only, and Python 3.9 compatible (students may have an
  older Python than the server).
- After changing it, bump `ENGINE_VERSION`, copy it to the test fixture and run the tests:

  ```bash
  cp src/autograder/student/engine.py tests/fixtures/template_graded_exercise/template/.grader/
  ```

- Once the change is in a Release, copy `engine.py` and `check.py` from it to
  `autograder-template-graded-exercise-python` (a pull request there) and to every assignment that
  is still open. Until the template has them, the `Template` workflow is red (see
  [CI and releases](#ci-and-releases)).

- Do not rename its public names (`load_tests`, `evaluate`, `local_runner`, `explain_difference`,
  `TestResult`…): the `check.py` of every assignment already accepted by students uses them, and
  their copy is not updated when you change it here.

## Code

The architecture and its dependency rule are in [`AGENTS.md`](AGENTS.md#architecture). Where
each piece lives in `src/autograder/`:

| Module | What it does |
|---|---|
| `domain/` | `Assignment`, `DeclaredAssignment`, `Submission`, `Template`, `TestSpec`, `TestOutcome`, `GradingResult`, `Job`, `PendingScore`. |
| `application/ports/` | `ClassroomPlatform`, `CodeHost`, `Workspace`, `Sandbox`, `LanguagePlugin`, the stores, `Clock`. |
| `application/use_cases/` | `check_assignment`, `manage_assignments`, `sync_assignments`, `manage_hidden_tests`, `watch_pushes`, `list_students`, `enqueue_job`, `request_grading`, `grade_submission`, `process_next_job`, `query_jobs`, `save_scores`, `service_health`, `recover_interrupted_work`. |
| `application/errors.py` | Errors with a machine-readable `code`, an English `message` and `params`. |
| `application/messages.py` | Every text students read (the Release). |
| `application/services.py` | `build_services`: wires the use cases to the ports. |
| `infrastructure/classroom50/` | `assignments.json`, student repository names, `result.json`, `scores.json`. |
| `infrastructure/github/` | The REST client and the code host (repositories, tarballs, Releases). |
| `infrastructure/filesystem/` | The work folder: templates and prepared submissions. |
| `infrastructure/docker/`, `infrastructure/local/` | The sandboxes. |
| `infrastructure/python/` | The Python plugin, on top of `student/engine.py`. |
| `infrastructure/postgres/` | Migrations and one store per aggregate. |
| `infrastructure/background.py` | Workers, score saver and watcher threads. |
| `api/` | Routers, DTOs (`schemas.py`), presenters, auth and error mapping. Descriptions and examples in `schemas.py` are the API docs: write them for someone trying the API in `/docs`. |
| `bootstrap.py` | The composition root. `main.py` is the entry point. |

- **All state goes in PostgreSQL**, never in files or memory: the service must resume where it
  stopped, and moving the database volume must be enough to move the service. The work folder is a
  disposable cache.
- **Schema changes are new migrations.** Add an entry at the end of `MIGRATIONS` in
  `infrastructure/postgres/migrations.py`; never edit one that has been released.
- **One process.** The background workers live in the API process, so the image runs a single
  worker. Grading parallelism is `GRADER_WORKERS`.
- **Endpoints are synchronous functions** (`def`, not `async def`): they call the database and
  GitHub with blocking clients, and FastAPI runs them in its thread pool.
- **Never run student code outside the sandbox.** `LocalSandbox` exists only for development and
  tests, behind `SANDBOX_INSECURE=true`.
- **Hidden tests never reach students.** The Release and `result.json` say whether a hidden test
  passed, never its input, expected output or the student's output.
- Classes whose name starts with `Test` but are not tests carry `__test__ = False`, so pytest does
  not try to collect them.
- Anything that writes to the `classroom50` repository must put `[skip ci]` in the commit message
  and batch writes, or it will spend Actions minutes on `publish-pages`.

## Tests

| Folder | What it tests |
|---|---|
| `tests/unit/` | Use cases with in-memory fakes of every port (`unit/fakes.py`), the engine, the Release text, the API error format. No database, no network. |
| `tests/integration/` | The real adapters against a fake GitHub (`tests/fake_github.py`) and PostgreSQL. |
| `tests/api/` | The whole application through HTTP, with its background workers. |
| `tests/security/` | One test per attack on the grade (see [`docs/security.md`](https://github.com/DIT-UPM/Autograder/blob/main/docs/security.md) in `Autograder`). Those in `docker/` need the real sandbox. |

The integration and API tests need a PostgreSQL server; they wipe the database they are given on
every test, so use a throw-away one:

```bash
docker run -d --rm --name grader-test-db -p 5433:5432 -e POSTGRES_PASSWORD=test postgres:16
pip install -e '.[dev]'
TEST_DATABASE_URL=postgresql://postgres:test@localhost:5433/postgres pytest
CLASSROOM50_SCHEMAS=~/classroom50/schemas TEST_DATABASE_URL=... pytest   # also checks the schemas
ruff check . && mypy && lint-imports
```

Without `TEST_DATABASE_URL`, only the unit tests run. All tests and checks must pass before
merging. Student code runs with `LocalSandbox`, except in `tests/security/docker/`, which needs
Docker and the sandbox image:

```bash
docker build -t grader-sandbox:test sandbox/python
SANDBOX_TEST_IMAGE=grader-sandbox:test TEST_DATABASE_URL=... pytest -m docker
```

A new attack comes with its test first, marked `@vulnerable("Vn")` (a strict xfail) until its fix
removes the mark.

`tests/fixtures/` holds only example material, never real course tests or solutions:

- `template_graded_exercise/`: the example assignment. `template/` is a copy of the whole
  `autograder-template-graded-exercise-python` repository, which is also the smoke-test
  assignment; `solution/` its reference solution; `partial/` partial solutions, with the score each
  one must get in `expected_scores.json`. How to copy the template again when it changes, and how
  to add a partial solution: its `README.md`. Its `.grader/engine.py` and `check.py` must stay
  identical to the ones in `src/autograder/student/` (a unit test checks it).

## CI and releases

`.github/workflows/ci.yml` runs on every pull request, and before every publication: ruff, mypy,
import-linter, the whole test suite with a PostgreSQL service, the sandbox image and the
Classroom 50 schemas (checked out at the commit the score format was checked against), and the
build of both images.
A test that skips in CI fails the run: every test has what it needs there.

`.github/workflows/template.yml` checks that
[`autograder-template-graded-exercise-python`](https://github.com/DIT-UPM/autograder-template-graded-exercise-python)
is in step with this repository: its `engine.py` and `check.py` are the ones in
`src/autograder/student/`, and its files the ones in the test fixture. It runs on pull requests,
on every push to `main` and every Monday, but it is not part of CI and blocks neither merging nor
publishing: the template takes the student-side files from a Release, so after changing them the
check stays red until the Release is out and the template updated.

`.github/workflows/publish.yml` runs the CI suite and then pushes
`ghcr.io/dit-upm/autograder-back` and `ghcr.io/dit-upm/autograder-sandbox-python`, for
`linux/amd64` and `linux/arm64`:

- **On every push to `main`** (so on every merged pull request), tagged `latest` and
  `sha-<commit>`. For now: once `main` only changes through pull requests, this will be reviewed.
- **On a tag `v<version>`**, which must match `version` in `pyproject.toml` (bump it in a pull
  request first; tag only with the maintainer's approval), tagged `<version>` and
  `<major>.<minor>` (a pre-release such as `v1.2.0-rc.1` only gets `<version>`). It also creates
  the GitHub Release with `engine.py`, `check.py` and their `SHA256SUMS`: the files templates copy
  into `.grader/`. Deployments pin these version tags, never `latest`.

Actions are pinned by commit SHA and base images by digest; Dependabot proposes the updates (pip,
Docker and GitHub Actions, weekly, after a 7-day cooldown). Every workflow starts with
`permissions: {}` and each job asks only for what it needs.

## Commits

English, in the conventional style already used in the history (`feat: …`, `fix: …`, `docs: …`).
