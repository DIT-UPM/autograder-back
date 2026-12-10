# autograder-back

A service that grades Python assignments on your own server and records the scores in Classroom 50,
without GitHub Actions. It waits for requests; its API is documented, and can be tried, at `/docs`.

Each teacher or teaching team runs their own deployment. One deployment serves several subjects:
each subject is a GitHub organization with its own Classroom 50, and the service reaches each one
with that organization's own token.

GitHub only stores the repositories. Classroom 50 is still the interface: enrollment, accepting
the assignment, the submissions page and the score export. Student code runs here, each submission
in its own throw-away container.

```
student ── push ──▶ student repo (no workflows: spends no minutes)
                          │
       auto-grader ◀──────┘  (on request, or on every push if watching is on)
           │
           ├─ runs the tests in a sandbox container without network
           ├─▶ Release "Grading: 7/9" in the student repo (what the student sees)
           └─▶ score in classroom50/<classroom>/scores.json (what Classroom 50 sees)
```

Conventions for working on this repository (language, layout, the shared engine, tests) are in
[`CONTRIBUTING.md`](CONTRIBUTING.md).

## Running it

The deployment (the Compose stack, `.env`, and the setup, backup, restore, stop and destroy
scripts) is moving to [`DIT-UPM/Autograder`](https://github.com/DIT-UPM/Autograder). Until then,
the last version of those files is in this repository's history, in commit `2846935`.

Two images are published to GHCR: `ghcr.io/dit-upm/autograder-back` (the service) and
`ghcr.io/dit-upm/autograder-sandbox-python` (where student code runs, `SANDBOX_IMAGE`). Each
release is tagged with its version (use these) and attaches `engine.py` and `check.py` to its
GitHub Release; `latest` follows `main`.

Once running, open `http://localhost:8000/docs`, press **Authorize**, paste `GRADER_API_TOKEN`,
and every request can be tried from there. `GET /health` (no token) says whether the database, the
sandbox image and the organizations' tokens are ready; `GET /organizations` says which
organizations the deployment serves and whether each token works.

### Organizations and their tokens

`GITHUB_ORGANIZATIONS` lists the organizations, separated by commas. Each one reads its token from
`GITHUB_TOKEN_<ORG>`: the organization's name upper-cased, with `-` as `_` (`prog-2026` reads
`GITHUB_TOKEN_PROG_2026`). An organization without its own variable uses `GITHUB_TOKEN`.

```
GITHUB_ORGANIZATIONS=prog-2026,redes-2026
GITHUB_TOKEN_PROG_2026=github_pat_...
GITHUB_TOKEN_REDES_2026=github_pat_...
```

A *fine-grained* token reaches one organization only, so create one per organization, with:

- **Resource owner:** the organization.
- **Repositories:** all of them (student repositories are created on the fly).
- **Permissions:**
  - **Contents: Read and write**, to download code, create Releases and write `scores.json`.
  - **Metadata: Read**.

A single classic token in `GITHUB_TOKEN` also works for every organization, but it carries all of
its owner's permissions everywhere: prefer one fine-grained token per organization.

Tokens expire. Write the dates down and renew them before the semester starts. A token that stops
working only affects its organization: `GET /organizations` shows it, and `GET /health` counts it
as failing. Adding or removing an organization means changing `.env` and restarting the service.

### Logging in from the web front end

Automation sends `GRADER_API_TOKEN` as `Authorization: Bearer <token>`. The web front end logs in
once with `POST /session {"secret": "..."}` and gets a session cookie (`HttpOnly`, `Secure`,
`SameSite=Strict`, valid for `SESSION_HOURS`, 12 by default), so the browser never keeps the
secret. With the cookie, requests that change something also send `X-Requested-With: autograder`.
After 5 wrong secrets in 15 minutes from the same address, logins are refused for a while.
`SESSION_COOKIE_SECURE=false` lets the cookie travel over plain HTTP, for local development only.

## Using it

### 1. Create the assignment in Classroom 50

With two options:

- **Grading: Manual**, with the assignment's points.
- **Do not use the built-in autograder** (`no_autograder`). The student repository is then an exact
  copy of the template, without workflows, and pushes trigger nothing in Actions.

An assignment created without the second option keeps the Classroom 50 autograder, so every push
spends minutes even if this service also grades it.

### 2. Add it to the service

Every assignment belongs to an organization. Below, `{org}` is the organization and `{assignment}`
stands for `/organizations/{org}/classrooms/{classroom}/assignments/{assignment}`.

The simplest way is to sync with the organization's Classroom 50:

```
POST /organizations/{org}/assignments/sync      {}                         all classrooms
POST /organizations/{org}/assignments/sync      {"classroom": "grupo-test"}   one classroom
POST /organizations/{org}/assignments/sync      {"dry_run": true}          only report changes
```

`GET /organizations/{org}/classrooms` lists the classrooms, and
`GET /organizations/{org}/assignments` the assignments the service grades. Sync reads the
assignments declared in Classroom 50 and:

- **adds** the gradable ones the service does not have: individual, with a template, and created
  with "Do not use the built-in autograder". Watching starts off;
- **updates** those whose template or branch changed, keeping their hidden tests and watch
  settings;
- **skips** the ones it cannot grade, saying why (for example, they still use the Classroom 50
  autograder);
- **reports as `missing`** the ones the service has but Classroom 50 no longer has. They are only
  removed with `"remove_missing": true`, because removing an assignment also removes its hidden
  tests. Removals go to the audit log.

An assignment can also be added or changed by hand:

```
PUT {assignment}       {"template": "my-org/my-assignment"}
```

`classroom` and `assignment` are the Classroom 50 slugs. The template is read with the
organization's token. Before saving, the service checks that the
assignment exists in Classroom 50 and is individual, and that the template's tests load. The
response lists warnings: for example, if the assignment still uses the Classroom 50 autograder, or
if the points do not add up to the ones Classroom 50 expects.

### 3. Grade

On request:

```
POST {assignment}/grade      {}
POST {assignment}/grade      {"students": ["ana"]}
POST {assignment}/grade      {"until": "2026-11-15T22:59:00Z"}
```

- Without `students`, it grades everyone who accepted the assignment.
- **`until`** grades what the branch had at that date: what was **pushed** on time. Dates are
  GitHub's push times, not the commits' own dates, which students can set. Only if GitHub has no
  push event at all for a repository, its commit dates are used (`date_source: commit`).
- **Repeated requests:** a commit already graded with the same tests is not graded again (the job
  ends as `already graded`), unless `force` is set. If the tests change, it is graded again. The
  service decides it from its own database, not from the Releases in the student's repository.
  Forced grading goes to the audit log.

Or on every push, turning watching on (it is off by default for every assignment):

```
PUT {assignment}/watch     {"enabled": true, "interval_seconds": 120}
```

Every `interval_seconds` the service checks which students have pushed and queues them. It is a
single GitHub query per round, and GitHub does not need to reach the server. `{"enabled": false}`
turns it off; `POST {assignment}/watch/run` does one round right away.

### 4. Follow the jobs and the scores

- `GET /jobs` (filters: `organization`, `classroom`, `assignment`, `user`, `status`) and
  `GET /jobs/{id}`: status, score, the result of each test, the Release link and errors.
- Scores reach Classroom 50 in batches, every `GRADER_SAVE_EVERY` seconds, in one commit per
  classroom. `GET /scores/pending` (filter: `organization`) lists the ones waiting, and
  `POST /scores/save` writes them now. If one organization fails, its scores stay pending and the
  others are written.
- `GET /audit` (filter: `organization`): hidden test changes, removed assignments and forced
  grading, with when they happened.

### Hidden tests

Students run the tests in the template's `.grader/tests.json` with `check.py`. The service runs
those and, optionally, hidden tests that only it knows:

```
PUT {assignment}/hidden-tests      {"tests": [ ... ]}
```

They use the same Classroom 50 format as `tests.json`, with `input` and `expected` inline, and run
in a sandbox of their own, on a fresh copy of the submission. In their Release, students see
whether each hidden test passed, but not its input, the expected output or their own output.
Changing them makes already graded submissions be graded again. Every change goes to the audit
log, with the tests' names and points but never their inputs or expected outputs.

Hidden tests can be `io`, `run` or `function`, but not `python`: student code runs inside pytest
and can change what it reports. A `function` test calls a function of the student and compares
the value returned, outside the sandbox, so its expected value never reaches student code:

```json
{"name": "Exercise 3 · hidden case 1", "type": "function", "run": "exercise_03_temperature.py",
 "function": "celsius_to_fahrenheit", "args": [37.5], "expected": 99.5, "tolerance": 1e-9,
 "points": 1}
```

`args` (an array) and `kwargs` (an object) are JSON values, and so is the value returned; numbers
may differ by `tolerance`. Visible tests can use the `function` type too, and students run them
with `check.py`. When most of an assignment's points come from visible pytest tests, saving it
warns: visible tests can be passed without solving the exercise, and hidden tests are what keeps
the grade honest.

## How scores reach Classroom 50

The score the service writes is the same one the web writes when a teacher enters a score by hand:
an entry with `"override": true` in `scores.json`, modelled on the web's code
(`web/src/domain/assignments/scoreOverride.ts`). That is why it shows up on the submissions page
and in the "Download scores" CSV, and why the Classroom 50 score collector leaves it alone.

- **`[skip ci]` on every score commit.** Every commit to the `classroom50` repository triggers its
  `publish-pages` workflow, which does spend minutes. Entering scores by hand on the web does
  trigger it, once per score.
- **Manual scores from teachers are kept.** If a teacher enters a score by hand on the web, grading
  again does not overwrite it (it is reported as `kept`); `force` does.

The service's scores are recognised by the `submit/manual-grader-` prefix. Checked against the
Classroom 50 code of 5 November 2026 (commit `b6d81a4`). If Classroom 50 changes the format of
`scores.json`, review `src/autograder/infrastructure/classroom50/`.

## Stopping, moving and backing up

All the state is in PostgreSQL: the assignments, their hidden tests and watch settings, the queue,
the grading history, the scores not yet written to Classroom 50, the sessions and the audit log. The
grader's own work folder is a cache inside its container and is not kept. Stopping and starting
resumes where it was: jobs left half-way are queued again, pending scores are written on the next
round, and watching continues from the last push it saw.

Backups, restoring, moving and removing the service are documented with the deployment, in
`DIT-UPM/Autograder`.

## Security

The threat model, the invariants, every known attack with its fix and test, and the residual
risks are in [`docs/security.md`](docs/security.md). In short:

- **Sandbox containers:**
  - no network;
  - no capabilities or privilege escalation, and an unprivileged user;
  - read-only file system except the submission (a tmpfs of `SANDBOX_DISK`, 100 MB by default)
    and a 64 MB `/tmp`; the grader's folder in it is read-only for the student;
  - memory, CPU and process limits;
  - a `timeout` and at most 1 MiB of output on each command;
  - hidden tests in a container of their own;
  - removed at the end. Containers left by a crash are removed when the service starts.
- **Isolated test harness.** pytest and student functions run through the engine's harness: no
  configuration, `conftest.py`, plugins or shadowing modules from the submission count.
- **No Docker socket for the grader.** It talks to Docker through `docker-proxy`, which only lets
  through container and image operations, on an internal network with no way out.
- **Safe download.** Repositories larger than `SUBMISSION_MAX_MB` (50 by default) are refused
  before downloading; tarballs are extracted with the `tarfile` `data` filter, without links, and
  only if they fit in that size.
- **Untouchable tests.** The `.grader/` folder and the assignment's `protected` files are always
  taken from the template. Whatever the student changes there does not count.
- **Secrets** (GitHub tokens, API token, database password) are only in `.env`, never in the
  database, the image, the logs or API responses, and never reach the sandbox containers. Each
  organization is reached only with its own token.

## Known limitations

- **Individual assignments only.** Group assignments are rejected.
- **The Release can be deleted.** The student can delete it in their repository. The score that
  counts is the one in `scores.json`.
- **Watch failures.** If grading a push fails (for example, GitHub does not respond), it is not
  retried until the next push. Check `GET /jobs?status=error` and ask again with
  `POST {assignment}/grade`.

## Development

See [`CONTRIBUTING.md`](CONTRIBUTING.md#tests). In short:

```bash
docker run -d --name grader-test-db -p 5433:5432 -e POSTGRES_PASSWORD=test postgres:16
pip install -e '.[dev]'
TEST_DATABASE_URL=postgresql://postgres:test@localhost:5433/postgres pytest
```

The tests grade the example assignment (`tests/fixtures/template_graded_exercise/`):

| Submission | Score |
|---|---|
| Untouched template | 0/7 |
| Exercise 1 solved | 2/7 |
| Exercise 2 with an extra space | 0/7 |
| Everything solved | 7/7 |

## License

[GNU AGPL-3.0-or-later](LICENSE), except the student-side files copied into every assignment
(`engine.py` and `check.py`), which are [MIT](LICENSES/MIT.txt) so that student work built from a
template is not bound by the AGPL. See [`NOTICE`](NOTICE).
