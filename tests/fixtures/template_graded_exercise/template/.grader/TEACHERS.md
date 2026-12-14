# For teachers: how assignment repositories work

This repository is the template every assignment graded by the
[DIT-UPM autograder](https://github.com/DIT-UPM/Autograder) starts from. Each assignment
repository is created from it and is the Classroom 50 template of one assignment. Students get a
copy of it, this file included, so never put anything in it they should not read, and never
solutions.

The full guide, from the template to the scores in Classroom 50, is the
[teacher guide](https://github.com/DIT-UPM/Autograder/blob/main/docs/teacher-guide.md). This file
is the short version, next to the files it talks about.

## What is in it

| Path | Audience | What it is |
|---|---|---|
| `README.md` | Students | The assignment statement and how to check and submit |
| `exercise_*.py` | Students | One per exercise, with a header comment saying what to do |
| `data/numbers.txt` | Students | Input data, protected: the grader always uses the template's copy |
| `check.py` | Students run it | Runs the visible tests on their computer. A copy, never edited here |
| `.vscode/settings.json`, `.vscode/tasks.json` | Students' editor | Type checking on, and the **Check my exercises** task |
| `.grader/README.md` | Students | "Do not touch this folder" |
| `.grader/assignment.toml` | Grader | Name, Python version, tests file, protected files |
| `.grader/tests.json` | Grader and `check.py` | The visible tests, in the Classroom 50 format |
| `.grader/test_exercise_03.py` | Grader and `check.py` | The pytest cases of exercise 3 |
| `.grader/engine.py` | Grader and `check.py` | The grading engine. A copy, never edited here |
| `.grader/TEACHERS.md` | Teachers | This file |
| `LICENSE` | Everyone | MIT, for every file in the repository |

## Language

This example is in English. Your assignments may use any language for what students read (the
`README.md`, the header comments, the test names). Two things must match exactly: the exercise
file names in the statement, in the repository and in `tests.json`.

`engine.py` and `check.py` print their messages in English: they are the same files in every
assignment and cannot be translated per assignment.

## This template is also the smoke test

It is a small working assignment: four exercises, 9 points, that use every test type. Created as
a Classroom 50 assignment, it checks the whole cycle (accept, push, grade, Release, score) on a
deployment before a real assignment goes out.

| Exercise | Points | What it exercises |
|---|---|---|
| 1. Greeting | 2 | `io` tests with `included` and `regex` comparison |
| 2. Average | 1 | an `io` test with `exact` comparison, and a protected data file (`data/numbers.txt`) |
| 3. Temperature | 4 | a `run` test (the function can be imported) and a `python` test (pytest, its 3 points split among its cases) |
| 4. Shopping | 2 | `function` tests: positional and keyword arguments, and a `tolerance` for numbers |

The untouched template scores 0/9. Its reference solution, which scores 9/9, and a set of partial
solutions with the score each one must get, are in `autograder-back`
([`tests/fixtures/template_graded_exercise/`](https://github.com/DIT-UPM/autograder-back/tree/main/tests/fixtures/template_graded_exercise)):
they are public because this is an example, not a graded assignment. Keep the solutions of real
assignments out of every repository students can read.

## Creating a new assignment

1. **Create the repository.** On GitHub, on this repository: **Use this template → Create a new
   repository**, in your subject's organization, private.
2. **Starting code.** Replace the example exercises with the assignment's own: one file per
   exercise, with its header comment. Delete `data/` and `.grader/test_exercise_03.py` if you do
   not use them.
3. **Tests.** Replace `.grader/tests.json` with the assignment's visible tests (the test types are
   in the teacher guide). `python` tests need pytest on the students' computers to run with
   `check.py`; `regex` tests show students the pattern, not a sample output. Tests students must
   not see go in the autograder as hidden tests (step 9), never here.
4. **Settings and README.** In `.grader/assignment.toml`, set `name` and the `protected` files
   (input data or provided modules students must not change). Rewrite `README.md` for students,
   without the note for teachers at its top.
5. **Engine.** `.grader/engine.py` and `check.py` must be the ones of the
   [`autograder-back` Release](https://github.com/DIT-UPM/autograder-back/releases) that matches
   your deployment. This template always has the latest ones; if your deployment runs an older
   version, take both files from its Release and check them against its `SHA256SUMS`.
6. **No workflows.** Do not add `.github/workflows/`: GitHub copies it into every student
   repository, and every push of every student would spend Actions minutes.
7. **Check it** with your reference solution, kept outside this repository: copy the solution's
   files over a clone of the new repository and run `python check.py`. It must give full marks,
   and the untouched repository 0.
8. **Mark it as a template** in **Settings → Template repository**. If the repository is
   private, give your classroom's team read access, so that Classroom 50 can copy it:

   ```bash
   gh api -X PUT orgs/<org>/teams/classroom50-<classroom>/repos/<org>/<repository> -f permission=pull
   ```

9. **Create the assignment in Classroom 50** from this repository, with **Grading: Manual** (the
   total points of the tests, hidden ones included) and **Do not use the built-in autograder**
   ticked. Then, in the autograder's web front end, sync the classroom to bring the assignment in,
   add the hidden tests, and turn push watching on if every push should be graded.

## Changing the tests while the assignment is running

- **Pushing to the assignment's repository is enough.** The grader reads the tests from the
  template, never from the students' repositories. Submissions already graded are graded again on
  the next request, because the tests changed.
- **Students keep their own copy.** Their `.grader/` (and so what `check.py` runs) is the copy they
  got when they accepted. If the change matters, tell them to copy the new `tests.json`.
- **Hidden tests** are not in the repository: change them in the autograder.

## Maintaining this template

- `engine.py` and `check.py` are never edited here. They change in `autograder-back`, which
  publishes them with each Release; copy both from the new Release, after checking them against
  its `SHA256SUMS`. The CI of `autograder-back` checks that the copies here match its own.
- `autograder-back` keeps a copy of this repository in its test fixtures, graded by its tests:
  change both in step, and update the expected scores of the partial solutions there.
- Every file is MIT-licensed. Nothing under the AGPL (the rest of the autograder) may be copied
  in.
- Never add `.github/workflows/`.
