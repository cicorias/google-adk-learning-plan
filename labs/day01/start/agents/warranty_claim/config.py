"""Use-case settings read from the environment (see .env.example at the repo root)."""
from __future__ import annotations

import os

MODEL = os.getenv("WARRANTY_MODEL", "gemini-3.5-flash")
TENANT = os.getenv("TENANT_ID", "oem-na")
