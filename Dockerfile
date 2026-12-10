# SPDX-License-Identifier: AGPL-3.0-or-later
# The grader service: FastAPI app + background workers.
#   docker build -t autograder-back .
FROM docker:27-cli@sha256:851f91d241214e7c6db86513b270d58776379aacc5eb9c4a87e5b47115e3065c AS docker-cli

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016

LABEL org.opencontainers.image.source=https://github.com/DIT-UPM/autograder-back

# Only the docker CLI: the daemon is the host's, reached through the socket proxy (DOCKER_HOST).
COPY --from=docker-cli /usr/local/bin/docker /usr/local/bin/docker

# uid 10001 is also the sandbox user, so files copied into a sandbox keep an owner the student
# code can write as.
RUN useradd --create-home --uid 10001 grader \
 && install -d -o 10001 -g 10001 /var/lib/grader

WORKDIR /usr/src/autograder
COPY pyproject.toml README.md LICENSE NOTICE ./
COPY LICENSES ./LICENSES
COPY src ./src
RUN pip install --no-cache-dir .

USER grader
EXPOSE 8000
# One process only: the background workers live in it. Grading parallelism is GRADER_WORKERS.
CMD ["uvicorn", "autograder.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
