# SPDX-License-Identifier: AGPL-3.0-or-later
# Image in which student code runs: docker build -t grader-sandbox:3.12 sandbox/python  (SANDBOX_IMAGE)
# It only contains Python and pytest. Containers from it run without network, so everything the
# assignments need (libraries, data) has to be here or in the assignment repository.
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

# uid 10001 must match SANDBOX_UID in src/autograder/infrastructure/docker/sandbox.py. The
# grader mounts /submission (and the grader folder in it) as size-limited tmpfs.
RUN pip install --no-cache-dir "pytest>=8,<9" \
 && useradd --create-home --uid 10001 student \
 && install -d -o 10001 -g 10001 /submission

# If an assignment needs libraries, add them here, with a pinned version:
# RUN pip install --no-cache-dir "numpy==2.1.*"

USER student
WORKDIR /submission
CMD ["sleep", "infinity"]
