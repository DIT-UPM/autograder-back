# SPDX-License-Identifier: AGPL-3.0-or-later
"""Sessions of the web front end: a login with the administrator secret, kept on the server."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Session:
    id_hash: str          # SHA-256 of the cookie's value: the value itself is never stored
    created_at: datetime
    expires_at: datetime
