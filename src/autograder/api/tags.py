# SPDX-License-Identifier: AGPL-3.0-or-later
"""Endpoint paths and the tags that group them in the API docs (/docs)."""
BASE_ENDPOINT = ""

# Service information and health
DEFAULT_TAG = "default"
DEFAULT_ENDPOINT = "/"
HEALTH_ENDPOINT = "/health"

# Logging in from the web front end
SESSION_TAG = "session"
SESSION_ENDPOINT = f"{BASE_ENDPOINT}/session"

# The organizations (one per subject) this deployment serves
ORGANIZATIONS_TAG = "organizations"
BASE_ORGANIZATIONS_ENDPOINT = f"{BASE_ENDPOINT}/organizations"
ORGANIZATION_ENDPOINT = f"{BASE_ORGANIZATIONS_ENDPOINT}/{{organization}}"

# Assignments of an organization: what is graded, hidden tests and push watching
ASSIGNMENTS_TAG = "assignments"
BASE_ASSIGNMENTS_ENDPOINT = f"{ORGANIZATION_ENDPOINT}/assignments"
ASSIGNMENT_ENDPOINT = f"{ORGANIZATION_ENDPOINT}/classrooms/{{classroom}}/assignments/{{assignment}}"

# Grading requests
GRADING_TAG = "grading"
GRADING_ENDPOINT = f"{ASSIGNMENT_ENDPOINT}/grade"

# Jobs: the queue and the grading history
JOBS_TAG = "jobs"
BASE_JOBS_ENDPOINT = f"{BASE_ENDPOINT}/jobs"

# Scores waiting to be written to Classroom 50
SCORES_TAG = "scores"
BASE_SCORES_ENDPOINT = f"{BASE_ENDPOINT}/scores"

# The audit log
AUDIT_TAG = "audit"
BASE_AUDIT_ENDPOINT = f"{BASE_ENDPOINT}/audit"

TAGS_METADATA = [
    {"name": DEFAULT_TAG, "description": "Service information and health."},
    {"name": SESSION_TAG,
     "description": "Logging in from the web front end: the administrator secret is exchanged "
                    "for a session cookie."},
    {"name": ORGANIZATIONS_TAG,
     "description": "The GitHub organizations (one per subject) this deployment serves, whether "
                    "their tokens work, and their classrooms."},
    {"name": ASSIGNMENTS_TAG,
     "description": "Classroom 50 assignments graded by this service, their hidden tests and "
                    "whether every push is graded automatically."},
    {"name": GRADING_TAG, "description": "Ask for submissions to be graded."},
    {"name": JOBS_TAG, "description": "The grading queue and its history."},
    {"name": SCORES_TAG,
     "description": "Scores graded but not yet written to Classroom 50 (they are written in "
                    "batches, one commit per classroom)."},
    {"name": AUDIT_TAG,
     "description": "Sensitive actions: hidden test changes, removed assignments and forced "
                    "grading, with when they happened."},
]
