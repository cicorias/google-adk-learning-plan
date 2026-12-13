"""Start the supporting services a lesson needs, locally, until Ctrl-C.

    uv run scripts/services.py 4            # labs/day04/solution: labor API, parts agent (A2A), ...
    uv run scripts/services.py final        # full solution, including the oem claims mock
    uv run scripts/services.py capstone --with-claim   # also the manifest-built claim service on :8000

Ports: dms 8100 (MCP, /mcp) | parts 8200 (A2A) | labor 8300 | oem 8400 | claim 8000
In another terminal: `mise run web -- 4` (the desk talks to these via DMS_MCP_URL / PARTS_AGENT_URL / ...).
"""
from __future__ import annotations

import argparse
import signal
import subprocess
import sys
import time
from pathlib import Path

from _common import CAPSTONE, ROOT, parse_day, py, tree_env, tree_for

# (name, first lesson, module/args, port, env var the desk reads)
SERVICES = [
    ("labor", 3, ["-m", "uvicorn", "labor_api.app:app"], 8300, None),
    ("dms", 3, ["-m", "dms_mcp.server", "streamable-http"], 8100, None),
    ("parts", 4, ["-m", "uvicorn", "parts_agent.agent:a2a_app"], 8200, None),
    ("oem", 7, ["-m", "uvicorn", "oem_claims.app:app"], 8400, None),
]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("day", nargs="?", default="final")
    ap.add_argument("--start", action="store_true", help="serve from the start tree")
    ap.add_argument("--with-claim", action="store_true", help="also run the capstone claim service on :8000")
    ap.add_argument("--dms-stdio", action="store_true", help="don't run DMS over HTTP (desk spawns it via stdio)")
    args = ap.parse_args()
    day = parse_day(args.day)
    lesson = CAPSTONE if day == 0 else day
    tree = tree_for(day, "start" if args.start else "solution")

    # Services run from the tree, so a relative TRACE_FILE would land in <tree>/.traces; `mise run traces` reads
    # it relative to the repo root. Hand every service the same absolute path.
    trace_file = Path(tree_env(tree).get("TRACE_FILE") or ".traces/spans.jsonl")
    trace_file = str(trace_file if trace_file.is_absolute() else ROOT / trace_file)

    procs: list[tuple[str, subprocess.Popen]] = []
    for name, first, cmd, port, _ in SERVICES:
        if lesson < first or (name == "dms" and args.dms_stdio):
            continue
        full = [*py(), *cmd] + (["--port", str(port), "--host", "127.0.0.1"] if "uvicorn" in cmd else [])
        env = tree_env(tree, {"PORT": str(port), "OTEL_SERVICE_NAME": name, "TRACE_FILE": trace_file})
        print(f"starting {name:6} on :{port}")
        procs.append((name, subprocess.Popen([str(c) for c in full], cwd=tree, env=env)))
    if args.with_claim:
        env = tree_env(tree, {"PORT": "8000", "DMS_MCP_URL": "http://127.0.0.1:8100/mcp", "TRACE_FILE": trace_file})
        procs.append(("claim", subprocess.Popen([*py(), "-m", "services.entry", "claim"], cwd=tree, env=env)))
        print("starting claim  on :8000")
    if not procs:
        print("this lesson needs no extra services")
        return
    print("\nPoint the desk at them (put in .env):\n  DMS_MCP_URL=http://127.0.0.1:8100/mcp\n"
          "  PARTS_AGENT_URL=http://127.0.0.1:8200\n  LABOR_API_URL=http://127.0.0.1:8300\n"
          "Ctrl-C to stop.\n")

    def stop(*_: object) -> None:
        for _, p in procs:
            p.terminate()
        for _, p in procs:
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
        sys.exit(0)

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    while True:
        for name, p in procs:
            if p.poll() is not None:
                print(f"{name} exited with {p.returncode}; stopping the rest", file=sys.stderr)
                stop()
        time.sleep(1)


if __name__ == "__main__":
    main()
