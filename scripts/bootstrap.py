"""One-time setup: Python deps, .env, agents-cli + ADK skills for your coding agent, generated labs.

    uv run scripts/bootstrap.py                         # skills for Claude Code (default), workspace scope
    uv run scripts/bootstrap.py --agent cursor --agent claude-code
    uv run scripts/bootstrap.py --global-skills         # install skills for your user instead of this repo
    uv run scripts/bootstrap.py --skip-agents-cli       # Python only
    uv run scripts/bootstrap.py --skills-only           # agents-cli + skills only

Tools (python, uv, node, gcloud, terraform) come from mise.toml: run `mise install` first (mise run setup does).
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys

from _common import ROOT, run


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
        run(["uv", "sync"], cwd=ROOT)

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
        rc = run(cmd, cwd=ROOT, check=False)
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
