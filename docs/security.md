# Security

The grader's source code is public, and the grade must stay trustworthy anyway: a student who
reads every line of it must not be able to get a score they did not earn, nor see what they are
not meant to see. This document describes the threat model, the invariants that keep the grade
trustworthy, what was done about each known attack, and what risk remains.

It moves to the `Autograder` repository with the rest of the documentation (plan, Phase 6).

## Threat model

The attacker is a student of the course. They:

- write anything in their own repository: code, configuration files, files with any name, Git
  history with any dates, Releases and tags;
- read the grader's source, the template, the visible tests and the engine (`.grader/`);
- run code on the grader's machine, inside the sandbox, every time they push.

They do not have: write access to the template, the `classroom50` repository or the grader's
database; network access from the sandbox; the grader's tokens.

Out of scope here: the teachers (trusted), GitHub and Docker themselves, and the host's operating
system. Each teacher or teaching team runs their own deployment, so whoever can log in to it is
trusted with every organization it serves; there are no per-user roles. The deployment's
credentials (GitHub tokens, administrator secret) are protected as V11 and V12 describe.

## Invariants

No change may weaken these. Each points to its tests (see the map below).

1. **What decides a score never comes from the student's repository.** Tests, test helpers,
   configuration and protected files come from the template or the database.
2. **The expected results of hidden tests never enter the sandbox.** The verdict is computed by
   the grader, outside the container, from what the student's program produced.
3. **Nothing in the student repository can change how a test runs**: no configuration files,
   plugins, `conftest.py`, or modules that shadow ones the harness imports.
4. **Hidden tests are never revealed**: their input, expected output and the student's output
   appear nowhere students can see (Release, `result.json`).
5. **The state of record is the database**, never anything a student can write (Releases, tags,
   commit dates).
6. **Student code runs only in the sandbox**, with bounded CPU, memory, processes, disk, output
   and time.
7. **No secrets in repositories.** Secrets only in the deployment's `.env` or secret files.

## How grading runs

1. The grader takes the head of the student's default branch, dated by when it was **pushed**
   (GitHub's repository activity API), not by the commit's own date. Only when GitHub has no
   push event at all for the branch, the commit's date is used, and the result says so
   (`date_source: commit`).
2. It downloads the repository (at most `SUBMISSION_MAX_MB`, checked before downloading and
   before extracting) and puts the template's grader folder (`.grader/`) and protected files over
   the student's copies. The grader's own `engine.py` goes into `.grader/` too.
3. Visible tests run in one sandbox; hidden tests run in **another**, on a pristine copy.
4. Each sandbox is a Docker container: no network, no capabilities, `no-new-privileges`,
   read-only root file system, unprivileged user, memory, CPU and process limits. The submission
   is on a size-limited tmpfs; the grader's folder is a separate root-owned tmpfs over it, which
   the student user cannot change, remove or replace.
5. Every command runs with a timeout and at most 1 MiB of output per stream; a command that
   writes more is stopped.
6. `python` (pytest) tests and `function` tests run through the harness
   (`python -I -X utf8 .grader/engine.py pytest|call`): isolated mode, the submission appended at
   the end of `sys.path`, no configuration, conftest or plugins from the submission, and the
   verdict reported after a one-time nonce, after which the harness exits at once.
7. The grader compares outputs and returned values with the expected ones **outside** the
   sandbox, records the grading in its database, publishes the Release and queues the score.

## Known attacks

| # | Attack | Fix | Tests |
|---|---|---|---|
| V1 | A `conftest.py`, `pytest.ini`, `pyproject.toml` or `setup.cfg` in the submission makes every pytest case pass | pytest runs with an empty grader-owned configuration (`-c`), `--noconftest`, no plugin autoloading, no cache provider, no `PYTEST_ADDOPTS`, `--import-mode=importlib` | `test_v1_*` |
| V2 | A `pytest.py` (or `json.py`, `xml/`...) in the submission replaces a module the harness imports | The harness runs in isolated mode (`-I`): the submission is not on `sys.path` while it starts, and is appended at the end afterwards | `test_v2_*` |
| V3 | Student code imported by pytest registers an exit hook that rewrites the report | No report file: the verdict is the last output line after a one-time nonce, and the harness exits with `os._exit` so exit hooks never run. Hidden tests cannot be `python` tests | `test_v3_*` |
| V4 | Visible tests can be passed by printing or returning the expected value, since students read them | Hidden tests; the `function` test type, whose expected value never enters the sandbox | `test_v4_*`, `docker/test_v4_*` |
| V5 | A program saves a hidden input to a file and shows it in a visible test | Hidden tests run in a sandbox of their own, on a pristine copy | `test_v5_*` |
| V6 | A forged Release makes the grader skip a commit as "already graded" | Only the grader's database (`graded_commits`: commit and tests fingerprint) decides it | `test_v6_*` |
| V7 | A commit dated before the deadline but pushed after it | Push times from GitHub's activity API, for lateness and for `until` | `test_v7_*` |
| V8 | Student output closes its code block in the Release and renders fake results | Fences longer than any backtick run in the text; names and reasons HTML-escaped on one line | `test_v8_*` |
| V9 | A program prints gigabytes, captured whole in the grader's memory | Output streamed and capped at 1 MiB per stream; the command is stopped | `test_v9_*`, `docker/test_v9_*` |
| V10 | A huge repository, archive or file fills the host's disk | Repository size checked before downloading, archive capped before extracting, `/submission` on a size-limited tmpfs | `test_v10_*`, `docker/test_v10_*` |
| V13 | A program run by an earlier test rewrites `.grader/`, so a later pytest test runs the student's tests | The grader's folder is a root-owned tmpfs, read-only for the student user | `docker/test_v13_*` |
| V11 | One personal token reaches every organization and repository of its owner; a token could leak through logs, errors or the API | One fine-grained token per organization, with only Contents and Metadata; each organization is reached only with its own token. Tokens live only in `.env`: they are left out of the settings' `repr` and never reach the database, logs, errors or API responses | `integration/test_organizations.py::test_both_organizations_are_graded_apart_each_with_its_own_token`, `::test_an_organization_whose_token_fails_does_not_stop_the_other`, `unit/test_settings.py::test_secrets_are_not_in_repr` |
| V12 | A front end keeps the administrator secret in the browser, where a script or another site can use it | The secret is exchanged once for a session: a random value in an `HttpOnly`, `Secure`, `SameSite=Strict` cookie, stored only as a hash and expiring after `SESSION_HOURS`. Changes with the cookie need `X-Requested-With: autograder`, which another site cannot send. 5 wrong secrets in 15 minutes lock that address out for the rest of the window, counted in the database | `api/test_api.py::test_login_gives_a_session_cookie_that_replaces_the_secret`, `::test_wrong_secrets_are_limited`, `unit/use_cases/test_access.py` |

The tests are in `autograder-back/tests/security/`; those in `docker/` need Docker and the
sandbox image (`SANDBOX_TEST_IMAGE`, marker `docker`).

## Invariants and their tests

| Invariant | Tests |
|---|---|
| 1. Nothing that decides a score comes from the student | `integration/test_grading.py::test_full_cycle` (tweaked `.grader/tests.json` scores 0), `integration/test_template_exercise.py::test_changing_the_protected_data_does_not_help`, `security/docker/test_v13_*`, `unit/test_python_plugin.py::test_the_grader_ships_its_own_engine` |
| 2. Hidden expected results never enter the sandbox | `security/test_v4_the_expected_value_is_not_reachable_from_the_submission`, `security/docker/test_v4_the_expected_value_is_nowhere_in_the_sandbox` |
| 3. The submission cannot change how tests run | `security/test_v1_*`, `security/test_v2_*`, `security/test_v3_*` |
| 4. Hidden tests are never revealed | `unit/use_cases/test_grade_submission.py::test_hidden_tests_run_but_are_not_shown`, `integration/test_persistence.py::test_hidden_tests_count_but_are_not_shown`, `security/test_v5_*` |
| 5. The state of record is the database | `security/test_v6_*`, `security/test_v7_*` |
| 6. Student code runs only in the bounded sandbox | `security/test_principles.py::test_6_*`, `security/test_v9_*`, `security/test_v10_*`, `security/docker/test_v9_*`, `security/docker/test_v10_*` |
| 7. No secrets in repositories | `security/test_principles.py::test_7_no_secrets_in_the_repository`; tokens out of logs and responses: the V11 tests |

## Residual risks

- **Visible pytest tests can still be forged.** Student code runs inside the pytest process; it
  can, for example, patch pytest's internals or look for the nonce in the harness's memory. The
  harness makes the known attacks fail, but this cannot be fully closed. Hidden tests cannot be
  `python` tests, and checking an assignment warns when more than half of its points come from
  visible pytest tests: score the work with hidden `function` or `io` tests.
- **Visible tests can be passed without solving the exercise**, by printing or returning what
  they expect: students can read them. This is by design; hidden tests are what keeps the grade
  honest.
- **A forged `function` value.** Student code can write a fake verdict line, but without the
  nonce it is ignored; it can return any value, but cannot know the expected one of a hidden test.
- **Hidden inputs reach student code**, as they must. They cannot leave the hidden tests'
  sandbox: no network, the sandbox is discarded, and the Release only says whether each hidden
  test passed (one bit per test).
- **The sandbox shares the host's kernel.** A kernel or Docker escape is out of scope. Stronger
  runtimes (gVisor, rootless Docker, user namespaces) are possible future hardening.
- **The local sandbox isolates nothing.** It exists for development and tests only, and refuses
  to run unless `SANDBOX_INSECURE=true`.
- **Push times depend on GitHub's activity API.** If GitHub has no push event at all for a
  repository's branch (for example, for activity older than it keeps), the grader falls back to
  the commit's own date, which the student can set. It logs a warning and marks the result with
  `date_source: commit`, so those grades can be reviewed. Any push, even a force push, adds an
  event, so a student cannot trigger this fallback by pushing.
- **The administrator secret opens everything.** Anyone with `GRADER_API_TOKEN` (or a session
  from it) manages every organization of the deployment, by design. Keep it long and random, and
  change it if it may have leaked: existing sessions end when they expire.
- **Failed logins are counted per address.** Behind a reverse proxy every request comes from the
  proxy's address, so the lock-out applies to everyone at once: someone guessing can keep the web
  login locked, but cannot get in. Automation with the bearer token is not affected.
- **Tokens are the teacher's own.** A fine-grained token acts with its owner's access to the
  organization, and it expires: grading and saving stop for that organization until it is
  renewed (the others go on). `GET /organizations` and `GET /health` show it.
- **Sensitive actions are logged, not prevented.** The audit log records hidden test changes,
  removals and forced grading, with when; with a single administrator it cannot say who.
- **Releases and tags are the student's to change.** They are only a report: the grade is in the
  database and in Classroom 50's `scores.json`, which students cannot write.

## Limits

| Setting | Default | What it bounds |
|---|---|---|
| `SUBMISSION_MAX_MB` | 50 | Repository size, download and extracted archive (also at most 10,000 files) |
| `SANDBOX_DISK` | `100m` | The submission's tmpfs in the sandbox |
| `SANDBOX_MEMORY` | `256m` | Memory of the sandbox (tmpfs included) |
| `SANDBOX_CPUS` | `1` | CPUs of the sandbox |
| `SANDBOX_PROCESSES` | 128 | Processes of the sandbox |
| test `timeout` | 10 s | Each command |
| (fixed) | 1 MiB | Output of each command, per stream |
| (fixed) | 64 MiB | `/tmp` in the sandbox |
