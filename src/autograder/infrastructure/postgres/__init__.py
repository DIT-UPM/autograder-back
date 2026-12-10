# SPDX-License-Identifier: AGPL-3.0-or-later
"""PostgreSQL: the whole state of the service.

Everything the service needs to resume where it stopped lives here, so copying the database volume
to another machine moves the service with it:

* `assignments`: what is graded, its hidden tests and whether its pushes are watched;
* `watch_state`: the last push seen on each student repository;
* `jobs`: the queue and the grading history (a queued job is a row with status `queued`);
* `pending_scores`: scores graded but not yet written to the classroom platform.
"""
