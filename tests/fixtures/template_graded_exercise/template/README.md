# Autograder example assignment

> **Teachers:** this is the template every assignment graded by the
> [DIT-UPM autograder](https://github.com/DIT-UPM/Autograder) starts from, and a small working
> assignment to try a deployment with. Read [`.grader/TEACHERS.md`](.grader/TEACHERS.md) before
> creating an assignment from it, and replace this note and the rest of this file with your own.

This is your repository for the example assignment. It has four short exercises.

## What is here

| File | Exercise |
|---|---|
| `exercise_01_greeting.py` | Greeting |
| `exercise_02_average.py` | Average of the numbers in `data/numbers.txt` |
| `exercise_03_temperature.py` | Celsius to Fahrenheit |
| `exercise_04_shopping.py` | Total price of a purchase, with a discount |
| `data/numbers.txt` | The numbers for exercise 2. Do not change it |
| `check.py` | Checks your exercises before you submit |

Each exercise file starts with a comment that says what to do. Write your program below it. Do
not change the `.grader/` folder.

## Before you submit: check

In VS Code: **Terminal → Run Task… → Check my exercises**. Or in the terminal:

```bash
python check.py        # every exercise
python check.py 1      # only exercise 1
```

`check.py` runs your programs with the same tests as the grader and compares what they print or
return with what is expected. When something fails, it shows the first line that differs, with
spaces marked as `·`, and the column where it differs.

The tests of exercise 3 use pytest. If `check.py` says it cannot find pytest, install it with
`python -m pip install pytest`.

## How to submit

Every `push` submits your work. Make a commit each time you finish an exercise:

```bash
git add exercise_01_greeting.py
git commit -m "Exercise 1 done"
git push
```

## Where to see your grade

The course grader runs the same tests as `check.py` on what you pushed, and may run more tests
of its own. A few minutes after your `push` (or when your teacher grades the assignment), an
entry called **Grading** appears under **Releases** on your repository's page, with the result
of each test.
