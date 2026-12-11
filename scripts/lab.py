"""Run a lesson's agents with the ADK CLI.

    uv run scripts/lab.py web 3             # adk web on labs/day03/solution/agents
    uv run scripts/lab.py web 3 --start     # ...on your start tree
    uv run scripts/lab.py web final         # the full solution
    uv run scripts/lab.py run 3 warranty_claim         # adk run (terminal chat) for one app
    uv run scripts/lab.py api 3             # adk api_server (REST, for scripted clients)
    uv run scripts/lab.py diff 3            # what the lesson changes (start -> solution)

Options: --port N, --session sqlite (persist sessions to .adk/sessions.db), -- extra adk args
"""
from __future__ import annotations

import argparse
import difflib
import sys

from _common import ROOT, adk, parse_day, run, tree_env, tree_for


def cmd_adk(args: argparse.Namespace, extra: list[str]) -> None:
    day = parse_day(args.day)
    tree = tree_for(day, "start" if args.start else "solution")
    env = tree_env(tree)
    services = []
    if args.session == "sqlite":
        (ROOT / ".adk").mkdir(exist_ok=True)
        services = ["--session_service_uri", f"sqlite:///{(ROOT / '.adk' / 'sessions.db').as_posix()}"]
    agents = tree / "agents"
    if args.cmd == "web":
        cmd = [*adk(), "web", "--port", str(args.port), *services, *extra, str(agents)]
    elif args.cmd == "api":
        cmd = [*adk(), "api_server", "--port", str(args.port), *services, *extra, str(agents)]
    else:  # run
        cmd = [*adk(), "run", *services, *extra, str(agents / (args.app or "warranty_claim"))]
    print(f"tree: {tree.relative_to(ROOT)}")
    run(cmd, cwd=ROOT, env=env)


def cmd_diff(args: argparse.Namespace) -> None:
    day = parse_day(args.day)
    start, sol = tree_for(day, "start"), tree_for(day, "solution")
    files = sorted({p.relative_to(start) for p in start.rglob("*") if p.is_file()} |
                   {p.relative_to(sol) for p in sol.rglob("*") if p.is_file()})
    changed = 0
    for rel in files:
        if "__pycache__" in rel.parts:
            continue
        a = (start / rel).read_text(encoding="utf-8").splitlines() if (start / rel).exists() else []
        b = (sol / rel).read_text(encoding="utf-8").splitlines() if (sol / rel).exists() else []
        if a != b:
            changed += 1
            sys.stdout.writelines(line + "\n" for line in difflib.unified_diff(
                a, b, f"start/{rel.as_posix()}", f"solution/{rel.as_posix()}", lineterm=""))
    print(f"\n{changed} file(s) differ")


def main() -> None:
    argv = sys.argv[1:]
    extra: list[str] = []
    if "--" in argv:
        i = argv.index("--")
        argv, extra = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["web", "run", "api", "diff"])
    ap.add_argument("day", help="1..10, capstone, or final")
    ap.add_argument("app", nargs="?", help="app folder for `run` (default warranty_claim)")
    ap.add_argument("--start", action="store_true", help="use the start tree")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--session", choices=["memory", "sqlite"], default="memory")
    args = ap.parse_args(argv)
    if args.cmd == "diff":
        cmd_diff(args)
    else:
        cmd_adk(args, extra)


if __name__ == "__main__":
    main()
