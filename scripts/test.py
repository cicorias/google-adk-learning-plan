"""Run the offline test suite (scripted model, no credentials needed).

    uv run scripts/test.py                 # full solution (solution/)
    uv run scripts/test.py 3               # labs/day03/solution
    uv run scripts/test.py 3 --start       # labs/day03/start (today's tests fail until the TODOs are done)
    uv run scripts/test.py all             # solution/ + every labs/*/solution, plus earlier-day tests on every start
    uv run scripts/test.py 3 -- -k mcp     # extra pytest args after --
"""
from __future__ import annotations

import argparse
import sys

from _common import CAPSTONE, DAYS, lab_dir_name, parse_day, py, run, tree_env, tree_for


def pytest(tree, extra: list[str], files: list[str] | None = None) -> int:
    targets = files if files is not None else [str(tree / "tests")]
    if files is not None and not files:
        return 0
    cmd = [*py(), "-m", "pytest", "-q", "-p", "no:cacheprovider", "--rootdir", str(tree),
           "--import-mode=importlib", *targets, *extra]
    return run(cmd, cwd=tree, env=tree_env(tree), check=False)


def earlier_tests(tree, day: int) -> list[str]:
    """Tests for lessons before `day` (they must pass on day's start)."""
    files = []
    for f in sorted((tree / "tests").glob("test_*.py")):
        stem = f.stem
        lesson = CAPSTONE if "capstone" in stem else int(stem[len("test_day"):len("test_day") + 2])
        if lesson < day:
            files.append(str(f))
    return files


def main() -> None:
    argv = sys.argv[1:]
    extra: list[str] = []
    if "--" in argv:
        i = argv.index("--")
        argv, extra = argv[:i], argv[i + 1:]
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("day", nargs="?", default="final")
    ap.add_argument("--start", action="store_true", help="test the start tree instead of the solution")
    args = ap.parse_args(argv)

    if args.day == "all":
        failures = []
        for name, tree, files in [("solution", tree_for(0), None)] + [
            (f"{lab_dir_name(d)}/solution", tree_for(d, "solution"), None) for d in DAYS] + [
            (f"{lab_dir_name(d)}/start (earlier lessons)", tree_for(d, "start"),
             earlier_tests(tree_for(d, "start"), d)) for d in DAYS]:
            print(f"\n=== {name}", flush=True)
            if pytest(tree, extra, files) not in (0, 5):
                failures.append(name)
        if failures:
            print("\nFAILED: " + ", ".join(failures), file=sys.stderr)
            raise SystemExit(1)
        print("\nall trees passed")
        return

    day = parse_day(args.day)
    tree = tree_for(day, "start" if args.start else "solution")
    raise SystemExit(pytest(tree, extra))


if __name__ == "__main__":
    main()
