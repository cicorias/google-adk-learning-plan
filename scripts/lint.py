"""Lint with ruff (pinned in the uv dev group; rules in pyproject.toml).

    uv run scripts/lint.py           # full rules: scripts/, solution/, every lesson's solution; imports: every start
    uv run scripts/lint.py --fix     # also apply safe fixes to scripts/

source/ is excluded: its lesson markers make it invalid for any single lesson. Fix problems there, then run
`mise run labs:generate`; the generator sorts every generated tree's imports itself.
Start trees are checked for import order only, because their TODO stubs leave unused imports on purpose.
"""
from __future__ import annotations

import argparse

from _common import LABS, ROOT, RUFF_CONFIG, SOLUTION, ruff, run


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fix", action="store_true", help="apply safe fixes to scripts/")
    args = ap.parse_args()

    if args.fix:
        run([*ruff(), "check", *RUFF_CONFIG, "--fix", "scripts"], cwd=ROOT, check=False)
    full = [ROOT / "scripts", SOLUTION, *sorted(LABS.glob("*/solution"))]
    starts = sorted(LABS.glob("*/start"))
    rc = run([*ruff(), "check", *RUFF_CONFIG, *full], cwd=ROOT, check=False)
    rc |= run([*ruff(), "check", *RUFF_CONFIG, "--select", "I", *starts], cwd=ROOT, check=False)
    raise SystemExit(rc)


if __name__ == "__main__":
    main()
