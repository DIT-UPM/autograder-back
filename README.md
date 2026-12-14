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

## Documentation

How to deploy it, use it and keep it safe is in
[`DIT-UPM/Autograder`](https://github.com/DIT-UPM/Autograder), with the Compose stack and its
scripts:

- [Deployment](https://github.com/DIT-UPM/Autograder/blob/main/docs/deployment.md): the server, one
  GitHub token per organization, backups, upgrades, the versions that go together.
- [Teacher guide](https://github.com/DIT-UPM/Autograder/blob/main/docs/teacher-guide.md):
  templates and tests, Classroom 50, hidden tests, grading, scores.
- [Security](https://github.com/DIT-UPM/Autograder/blob/main/docs/security.md): the threat model,
  the invariants, every known attack with its fix and its test here, the residual risks.
- [Architecture](https://github.com/DIT-UPM/Autograder/blob/main/docs/architecture.md) and
  [extending](https://github.com/DIT-UPM/Autograder/blob/main/docs/extending.md) (a new language
  or classroom platform).

## Images and the API

Two images are published to GHCR on every release: `ghcr.io/dit-upm/autograder-back` (the
service, port 8000) and `ghcr.io/dit-upm/autograder-sandbox-python` (where student code runs,
`SANDBOX_IMAGE`). Each release is tagged with its version and attaches `engine.py` and `check.py`
to its GitHub Release; `latest` follows `main`.

The API is documented, and can be tried, at `/docs`: press **Authorize** and paste
`GRADER_API_TOKEN`. `GET /health` (no token) says whether the database, the sandbox image and the
organizations' tokens are ready. Errors are `{"code", "message", "params"}`. The web front end
([`autograder-front`](https://github.com/DIT-UPM/autograder-front)) logs in with
`POST /session` and a session cookie instead of the token.

Configuration is read from the environment; every variable is documented in `.env.example` of
`Autograder`. Organizations and their tokens: `GITHUB_ORGANIZATIONS` (comma-separated) and
`GITHUB_TOKEN_<ORG>` for each (the name upper-cased, every other character as `_`), with
`GITHUB_TOKEN` as the fallback.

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

## Development

See [`CONTRIBUTING.md`](CONTRIBUTING.md#tests). In short:

```bash
docker run -d --name grader-test-db -p 5433:5432 -e POSTGRES_PASSWORD=test postgres:16
pip install -e '.[dev]'
TEST_DATABASE_URL=postgresql://postgres:test@localhost:5433/postgres pytest
```

The tests grade the example assignment (`tests/fixtures/template_graded_exercise/`, a copy of
[`autograder-template-graded-exercise-python`](https://github.com/DIT-UPM/autograder-template-graded-exercise-python)):
the untouched template scores 0/9, the reference solution 9/9, and each partial solution the score
in `expected_scores.json`.

## License

[GNU AGPL-3.0-or-later](LICENSE), except the student-side files copied into every assignment
(`engine.py` and `check.py`), which are [MIT](LICENSES/MIT.txt) so that student work built from a
template is not bound by the AGPL. See [`NOTICE`](NOTICE).
