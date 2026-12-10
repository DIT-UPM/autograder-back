# SPDX-License-Identifier: AGPL-3.0-or-later
"""Entry point: `uvicorn autograder.main:app`."""
import logging
import os

from autograder.bootstrap import create_app

logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"),
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = create_app()
