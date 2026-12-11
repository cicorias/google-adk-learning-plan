"""Use-case settings read from the environment (see .env.example at the repo root)."""
from __future__ import annotations

import os

MODEL = os.getenv("WARRANTY_MODEL", "gemini-3.5-flash")
TENANT = os.getenv("TENANT_ID", "oem-na")
CONFIRM_ABOVE_USD = float(os.getenv("CONFIRM_ABOVE_USD", "1000"))
DMS_MCP_URL = os.getenv("DMS_MCP_URL", "")          # empty -> spawn the DMS MCP server over stdio
LABOR_API_URL = os.getenv("LABOR_API_URL", "http://127.0.0.1:8300")
PARTS_AGENT_URL = os.getenv("PARTS_AGENT_URL", "http://127.0.0.1:8200")
