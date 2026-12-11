"""Run the eval gate with `adk eval` (needs model credentials; exits non-zero on any failed case).

    uv run scripts/evals.py 9                    # labs/day09/solution, warranty_claim evals
    uv run scripts/evals.py final --num-runs 3   # full solution
    uv run scripts/evals.py capstone --manifest  # the manifest-built use case and its bundle's eval set

Start the supporting services first (`mise run services -- 9`) so the DMS, labor and parts tools answer.
"""
from __future__ import annotations

import argparse
import os
import tempfile
from pathlib import Path

from _common import CAPSTONE, ROOT, adk, parse_day, run, tree_env, tree_for


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("day", nargs="?", default="final")
    ap.add_argument("--start", action="store_true")
    ap.add_argument("--num-runs", type=int, default=1)
    ap.add_argument("--manifest", action="store_true", help="evaluate the manifest-built app (capstone)")
    ap.add_argument("--storage", default=os.getenv("ADK_EVAL_STORAGE_URI", ""), help="gs://... to keep results")
    args = ap.parse_args()
    day = parse_day(args.day)
    tree = tree_for(day, "start" if args.start else "solution")
    if day not in (0, CAPSTONE) and day < 9:
        raise SystemExit("eval sets arrive in lesson 9")

    if args.manifest:
        bundle = tree / "usecases" / "warranty-claim"
        agents_dir = Path(tempfile.mkdtemp(prefix="eval-agents-"))
        pkg = agents_dir / "usecase"
        pkg.mkdir()
        (pkg / "__init__.py").write_text("from . import agent  # noqa: F401\n")
        (pkg / "agent.py").write_text(
            f"from platform_kit.manifest import build_app\napp = build_app({str(bundle / 'manifest.yaml')!r})\n")
        agent, evals = pkg, bundle / "evals"
    else:
        agent, evals = tree / "agents" / "warranty_claim", tree / "agents" / "warranty_claim" / "evals"

    cmd = [*adk(), "eval", str(agent), str(evals / "core.evalset.json"),
           "--config_file_path", str(evals / "test_config.json"), "--num_runs", str(args.num_runs),
           "--print_detailed_results"]
    if args.storage:
        cmd += ["--eval_storage_uri", args.storage]
    run(cmd, cwd=ROOT, env=tree_env(tree))  # non-zero exit propagates: this is the CI gate


if __name__ == "__main__":
    main()
