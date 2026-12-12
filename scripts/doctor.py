"""Check the toolchain and credentials. Exits non-zero only for missing required tools.

    uv run scripts/doctor.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

from _common import ROOT, load_dotenv

REQUIRED = {"uv": ["uv", "--version"], "python": [sys.executable, "--version"]}
OPTIONAL = {
    "node": ["node", "--version"],
    "gcloud": ["gcloud", "--version"],
    "terraform": ["terraform", "-version"],
    "agents-cli": ["agents-cli", "--version"],
    "claude": ["claude", "--version"],
}


def version(cmd: list[str]) -> str | None:
    if not shutil.which(cmd[0]) and cmd[0] != sys.executable:
        return None
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        return (out.stdout or out.stderr).strip().splitlines()[0]
    except Exception:  # noqa: BLE001
        return None


def main() -> None:
    ok = True
    print("tools")
    for name, cmd in {**REQUIRED, **OPTIONAL}.items():
        v = version(cmd)
        mark = "ok " if v else ("MISSING" if name in REQUIRED else "-- ")
        ok &= bool(v) or name not in REQUIRED
        print(f"  {mark:7} {name:11} {v or ''}")
    if sys.version_info[:2] != (3, 14):
        print(f"  note    python is {sys.version.split()[0]}; this repo targets 3.14 (mise install)")

    env = {**load_dotenv(), **os.environ}
    print("\nmodel access (for adk web / adk eval; offline tests need none)")
    if env.get("GOOGLE_API_KEY") and env.get("GOOGLE_API_KEY") != "offline-tests":
        print("  ok      GOOGLE_API_KEY set (Gemini API)")
    elif env.get("GOOGLE_GENAI_USE_ENTERPRISE", "").lower() == "true" and env.get("GOOGLE_CLOUD_PROJECT"):
        adc = version(["gcloud", "auth", "application-default", "print-access-token"])
        print(f"  {'ok ' if adc else '!! '}     Agent Platform: project {env['GOOGLE_CLOUD_PROJECT']}"
              + ("" if adc else "  (run: gcloud auth application-default login)"))
    else:
        print("  --      none configured: set GOOGLE_API_KEY, "
              "or GOOGLE_GENAI_USE_ENTERPRISE=true + GOOGLE_CLOUD_PROJECT")
    if env.get("ANTHROPIC_API_KEY"):
        print("  ok      ANTHROPIC_API_KEY set (LiteLLM / direct Claude)")

    print("\nrepo")
    for p in ["solution", "labs", ".env", ".mcp.json", ".claude/skills"]:
        print(f"  {'ok ' if (ROOT / p).exists() else '-- '}     {p}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
