# @file 1
"""Make the tree importable the same way `adk web` sees it: <tree>/ and <tree>/agents on sys.path."""
from __future__ import annotations

import os
import sys
from pathlib import Path

TREE = Path(__file__).resolve().parent.parent
for p in (TREE, TREE / "agents", Path(__file__).resolve().parent):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

# Offline defaults: no network services, no cloud exporters, deterministic settings.
os.environ.setdefault("GOOGLE_API_KEY", "offline-tests")
os.environ.setdefault("TRACE_FILE", str(TREE / ".traces" / "test-spans.jsonl"))
os.environ.pop("DMS_MCP_URL", None)
os.environ.pop("OEM_CLAIMS_OAUTH_CLIENT_ID", None)
os.environ.pop("MODEL_ARMOR_PROMPT_TEMPLATE", None)
for var in ("MODEL_FAST", "MODEL_REASONING", "MODEL_FALLBACK"):
    os.environ.pop(var, None)
