# The example assignment

- `template/`: a copy of
  [`autograder-template-graded-exercise-python`](https://github.com/DIT-UPM/autograder-template-graded-exercise-python),
  the example assignment and template. When the template changes, copy it again from a clone
  next to this repository's (the `Template` workflow fails until they match):

  ```bash
  rm -rf tests/fixtures/template_graded_exercise/template
  mkdir tests/fixtures/template_graded_exercise/template
  git -C ../autograder-template-graded-exercise-python archive HEAD |
    tar -x -C tests/fixtures/template_graded_exercise/template
  ```

- `solution/`: its reference solution, copied over the template. Public, because this is an
  example and not a graded assignment.
- `partial/<name>/`: partial solutions, each copied over its `base` (the template, or the template
  with the solution). To add one: a folder here and its entry in `expected_scores.json`.
- `expected_scores.json`: the score each submission must get, in total and per test. The tests
  grade every one of them (`tests/integration/test_template_exercise.py`); they are also meant
  for the end-to-end test of a real deployment (`docs/end-to-end-test.md` in `Autograder`).

Every file here is MIT-licensed, like the template (see `NOTICE`).
