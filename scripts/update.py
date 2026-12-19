"""Update what setup installed: mise tools, Python deps, agents-cli and its skills, the ADK docs MCP server.

    uv run --no-project scripts/update.py check                  # report what is out of date; changes nothing
    uv run --no-project scripts/update.py all                    # tools + deps + agents-cli + mcp
    uv run --no-project scripts/update.py tools [node ...]       # mise upgrade, within the ranges in mise.toml
    uv run --no-project scripts/update.py deps [--package NAME]  # uv lock --upgrade (within pyproject.toml) + uv sync
    uv run --no-project scripts/update.py deps --pypi            # same, from pypi.org (for a committed uv.lock)
    uv run --no-project scripts/update.py agents-cli [--global]  # uv tool upgrade google-agents-cli + skills
    uv run --no-project scripts/update.py mcp                    # refresh the uvx env of each uvx server in .mcp.json

Nothing here moves a version range: a new Python minor, Node major or google-adk minor (the repo targets 2.16.x)
is a deliberate edit to mise.toml or pyproject.toml, plus CLAUDE.md. `check` lists what lies outside the ranges.

`setup:skills` does not update the CLI: `agents-cli setup` sees it is installed and only prints a hint, and
`uvx google-agents-cli` reuses the installed version. So `agents-cli` here runs `uv tool upgrade` first.

Package index: uv's own configuration decides (~/.config/uv/uv.toml, UV_INDEX_URL / UV_DEFAULT_INDEX), so a company
proxy or mirror keeps working. The committed uv.lock must resolve from pypi.org (CLAUDE.md): `deps` warns when the
new lock names another index, and `deps --pypi` resolves from pypi.org instead, for whoever commits the lock.
Runs with --no-project so no implicit sync happens before the lock.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import tomllib
import urllib.request

from _common import ROOT, run, run_retried

PYPI = "https://pypi.org/simple"
UVX_VALUE_OPTIONS = {"--from", "--with", "--python", "-p", "--index", "--default-index", "--with-requirements"}


def index_env(pypi: bool) -> dict[str, str] | None:
    """None keeps uv's configured index (proxy, mirror); --pypi overrides it for this command only."""
    return {**os.environ, "UV_DEFAULT_INDEX": PYPI} if pypi else None


def foreign_registries() -> set[str]:
    """Indexes other than pypi.org that uv.lock resolved packages from."""
    lock = ROOT / "uv.lock"
    if not lock.exists():
        return set()
    found = set(re.findall(r'registry = "([^"]+)"', lock.read_text(encoding="utf-8")))
    return {r for r in found if r.rstrip("/") != PYPI}


def section(title: str) -> None:
    print(f"\n== {title}", flush=True)


# ------------------------------------------------------------------------------------------------ check
def latest_on_pypi(package: str) -> str | None:
    try:
        with urllib.request.urlopen(f"https://pypi.org/pypi/{package}/json", timeout=15) as resp:
            return json.load(resp)["info"]["version"]
    except Exception:  # noqa: BLE001
        return None


def locked_version(package: str) -> str | None:
    lock = ROOT / "uv.lock"
    if not lock.exists():
        return None
    for pkg in tomllib.loads(lock.read_text(encoding="utf-8")).get("package", []):
        if pkg.get("name") == package:
            return pkg.get("version")
    return None


def check() -> None:
    section("mise tools: newer within mise.toml ranges (update:tools installs these)")
    run(["mise", "outdated"], cwd=ROOT, check=False)
    section("mise tools: newer outside the ranges (a deliberate mise.toml edit)")
    run(["mise", "outdated", "--bump"], cwd=ROOT, check=False)

    section("Python deps within pyproject.toml ranges (update:deps applies these)")
    run(["uv", "lock", "--upgrade", "--dry-run"], cwd=ROOT, check=False)
    adk_locked, adk_latest = locked_version("google-adk"), latest_on_pypi("google-adk")
    if adk_latest and adk_locked and adk_latest != adk_locked:
        same_minor = adk_latest.split(".")[:2] == adk_locked.split(".")[:2]
        print(f"google-adk: locked {adk_locked}, latest on PyPI {adk_latest}"
              + (" (in range: update:deps picks it up)" if same_minor else
                 " (a new minor, outside pyproject.toml's range: bumping it is a deliberate change, see CLAUDE.md)"))

    section("uv tools (update:agents-cli upgrades google-agents-cli)")
    run(["uv", "tool", "list", "--outdated"], cwd=ROOT, check=False)


# ------------------------------------------------------------------------------------------------ updates
def tools(extra: list[str]) -> None:
    section("mise tools, within the ranges in mise.toml")
    run(["mise", "upgrade", *extra], cwd=ROOT)


def deps(packages: list[str], pypi: bool = False) -> None:
    section("Python deps, within the ranges in pyproject.toml" + (" (resolved from pypi.org)" if pypi else ""))
    upgrade = [a for p in packages for a in ("--upgrade-package", p)] or ["--upgrade"]
    if run_retried(["uv", "lock", *upgrade], "uv lock", env=index_env(pypi)) != 0:
        raise SystemExit("uv lock failed")
    if run_retried(["uv", "sync"], "uv sync", env=index_env(pypi)) != 0:
        raise SystemExit("uv sync failed")
    run(["git", "diff", "--stat", "--", "uv.lock"], cwd=ROOT, check=False)
    if foreign := foreign_registries():
        print(f"!! uv.lock now resolves from {', '.join(sorted(foreign))}, not {PYPI}. Fine for local use, but don't "
              "commit it: CLAUDE.md requires a pypi.org lock (update:deps -- --pypi where pypi.org is reachable).")


def agents_cli(global_skills: bool) -> None:
    section("agents-cli (the CLI)")
    if run(["uv", "tool", "upgrade", "google-agents-cli"], cwd=ROOT, check=False) != 0:
        raise SystemExit("google-agents-cli is not a uv tool here. "
                         "Install it and the skills with: mise run setup:skills")
    run(["agents-cli", "--version"], cwd=ROOT, check=False)

    section("agents-cli skills")
    if not shutil.which("npx"):
        raise SystemExit("npx not on PATH: run `mise install`, then `mise run setup:skills` "
                         "(skills copied without npx can't be updated in place)")
    cmd = ["agents-cli", "update", "--yes"] + ([] if global_skills else ["--workspace"])
    if run_retried(cmd, "agents-cli update") != 0:
        raise SystemExit("agents-cli update failed. To reinstall the skills: mise run setup:skills")


def uvx_tool_prefix(args: list[str]) -> list[str] | None:
    """uvx options plus the executable, without the server's own arguments."""
    i = 0
    while i < len(args):
        if args[i] in UVX_VALUE_OPTIONS:
            i += 2
        elif args[i].startswith("-"):
            i += 1
        else:
            return args[: i + 1]
    return None


def mcp() -> None:
    section("uvx MCP servers in .mcp.json (refreshes the cached environment)")
    servers = json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8")).get("mcpServers", {})
    for name, spec in servers.items():
        prefix = uvx_tool_prefix(spec.get("args", [])) if spec.get("command") == "uvx" else None
        if not prefix:
            print(f"   {name}: not a uvx server, skipped")
            continue
        if run_retried(["uvx", "--refresh", *prefix, "--version"], f"refresh {name}") != 0:
            raise SystemExit(f"could not refresh MCP server {name}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="report what is out of date; changes nothing")
    sub.add_parser("all", help="tools, deps, agents-cli, mcp")
    p_tools = sub.add_parser("tools", help="mise upgrade within mise.toml ranges")
    p_tools.add_argument("tool", nargs="*", help="only these tools (default: all in mise.toml)")
    p_deps = sub.add_parser("deps", help="uv lock --upgrade within pyproject.toml ranges, then uv sync")
    p_deps.add_argument("--package", action="append", default=[], help="upgrade only this package (repeatable)")
    p_deps.add_argument("--pypi", action="store_true",
                        help=f"resolve from {PYPI} instead of uv's configured index (for a committed uv.lock)")
    p_cli = sub.add_parser("agents-cli", help="upgrade the agents-cli tool, then its skills")
    p_cli.add_argument("--global", dest="global_skills", action="store_true",
                       help="update user-level skills instead of this repo's (setup --global-skills)")
    sub.add_parser("mcp", help="refresh uvx MCP servers from .mcp.json")
    args = ap.parse_args()

    if args.cmd == "check":
        check()
        return
    if args.cmd in {"tools", "all"}:
        tools(getattr(args, "tool", []))
    if args.cmd in {"deps", "all"}:
        deps(getattr(args, "package", []), getattr(args, "pypi", False))
    if args.cmd in {"agents-cli", "all"}:
        agents_cli(getattr(args, "global_skills", False))
    if args.cmd in {"mcp", "all"}:
        mcp()
    print("\nNext: mise run ci (deps changed?), review `git diff uv.lock mise.toml`, restart your coding agent "
          "(skills, MCP).")


if __name__ == "__main__":
    main()
