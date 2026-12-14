"""One-time setup: Python deps, .env, agents-cli + ADK skills for your coding agent, generated labs.

    uv run --no-project scripts/bootstrap.py                     # skills for Claude Code (default), workspace scope
    uv run --no-project scripts/bootstrap.py --agent cursor --agent claude-code
    uv run --no-project scripts/bootstrap.py --global-skills     # install skills for your user instead of this repo
    uv run --no-project scripts/bootstrap.py --skip-agents-cli   # Python only
    uv run --no-project scripts/bootstrap.py --skills-only       # agents-cli + skills only

Tools (python, uv, node, gcloud, terraform) come from mise.toml: run `mise install` first (mise run setup does).

The script is stdlib-only and runs with --no-project, so its own `uv sync` (retried) is the first to touch the index.
Package mirrors can return 404 for a file they list until they have cached it, and then serve it on the next try.
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import time

from _common import ROOT, run

ATTEMPTS = 4


def run_retried(cmd: list[str], what: str) -> int:
    """Run cmd up to ATTEMPTS times: lagging package mirrors fail on files they haven't cached yet."""
    for attempt in range(1, ATTEMPTS + 1):
        rc = run(cmd, cwd=ROOT, check=False)
        if rc == 0 or attempt == ATTEMPTS:
            return rc
        delay = 2 * attempt
        print(f"   {what} failed (exit {rc}); retrying in {delay}s ({attempt + 1}/{ATTEMPTS})", file=sys.stderr)
        time.sleep(delay)
    return rc


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--agent", action="append",
                    help="coding agent(s) for ADK skills (default: claude-code; 'all' for every supported agent)")
    ap.add_argument("--global-skills", action="store_true", help="install skills globally, not in this repo")
    ap.add_argument("--skip-agents-cli", action="store_true")
    ap.add_argument("--skills-only", action="store_true", help="only (re)run agents-cli setup")
    args = ap.parse_args()

    if not args.skills_only:
        print("== Python environment (uv)")
        rc = run_retried(["uv", "sync"], "uv sync")
        if rc != 0:
            raise SystemExit(rc)

    env_file, example = ROOT / ".env", ROOT / ".env.example"
    if not args.skills_only and not env_file.exists() and example.exists():
        shutil.copy(example, env_file)
        print("== created .env from .env.example: set GOOGLE_API_KEY or GOOGLE_CLOUD_PROJECT")

    if not args.skip_agents_cli:
        agents = args.agent or [os.getenv("AGENTS_CLI_AGENT", "claude-code")]
        print(f"== agents-cli + ADK skills for: {', '.join(agents)}")
        if not shutil.which("npx"):
            print("   (node/npx not on PATH: skills will be copied instead of installed; run `mise install`)")
        cmd = ["uvx", "google-agents-cli", "setup", "--skip-auth"]
        if not args.global_skills:
            cmd.append("--workspace")
        for a in agents:
            cmd += ["--agent", a]
        rc = run_retried(cmd, "agents-cli setup")
        if rc != 0:
            print("   agents-cli setup failed; retry later with: mise run setup:skills", file=sys.stderr)

    if args.skills_only:
        return
    print("== labs")
    run(["uv", "run", "--no-sync", str(ROOT / "scripts" / "labs.py"), "check"], cwd=ROOT, check=False)

    print("""
Done. Next:
  mise run doctor              check tools and credentials
  mise run test -- 1           offline tests for lesson 1 (no credentials needed)
  mise run web -- 1 --start    start lesson 1 in the ADK dev UI (needs a model: see .env)
ADK docs for your coding agent: .mcp.json registers the adk-docs MCP server for Claude Code.""")


if __name__ == "__main__":
    main()
