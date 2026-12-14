"""Run the eval gate with `adk eval` (needs model credentials; exits non-zero on any failed case).

    uv run scripts/evals.py 9                    # labs/day09/solution, warranty_claim evals
    uv run scripts/evals.py final --num-runs 3   # full solution
    uv run scripts/evals.py capstone --manifest  # the manifest-built use case and its bundle's eval set
    EVAL_JUDGE_MODEL=... EVAL_SIMULATOR_MODEL=... uv run scripts/evals.py final   # override test_config.json

Fewer 429s: cases run --parallelism at a time (default 2, ADK's own default is 4); the judge and the user
simulator can use other models than the agent, so they draw on other quota (docs/evaluation.md § 8).

Start the supporting services first (`mise run services -- 9`) so the DMS, labor and parts tools answer.
"""
from __future__ import annotations

import argparse
import json
import os
import tempfile
from pathlib import Path

from _common import CAPSTONE, ROOT, adk, parse_day, run, tree_env, tree_for


def _config(path: Path) -> Path:
    """test_config.json, with the judge and simulator models replaced if EVAL_JUDGE_MODEL / EVAL_SIMULATOR_MODEL
    are set. The copy goes to a temp file, so the checked-in config stays the reviewed default."""
    judge, simulator = os.getenv("EVAL_JUDGE_MODEL"), os.getenv("EVAL_SIMULATOR_MODEL")
    if not (judge or simulator):
        return path
    config = json.loads(path.read_text(encoding="utf-8"))
    for criterion in config.get("criteria", {}).values():
        if judge and isinstance(criterion, dict) and "judge_model_options" in criterion:
            criterion["judge_model_options"]["judge_model"] = judge
    if simulator and "user_simulator_config" in config:
        config["user_simulator_config"]["model"] = simulator
    out = Path(tempfile.mkdtemp(prefix="eval-config-")) / "test_config.json"
    out.write_text(json.dumps(config, indent=2), encoding="utf-8")
    print(f"eval config: judge={judge or '(config)'} simulator={simulator or '(config)'} -> {out}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("day", nargs="?", default="final")
    ap.add_argument("--start", action="store_true")
    ap.add_argument("--num-runs", type=int, default=1)
    ap.add_argument("--manifest", action="store_true", help="evaluate the manifest-built app (capstone)")
    ap.add_argument("--storage", default=os.getenv("ADK_EVAL_STORAGE_URI", ""), help="gs://... to keep results")
    ap.add_argument("--parallelism", type=int, default=int(os.getenv("EVAL_PARALLELISM", "2")),
                    help="eval cases run at once (default 2; fewer bursts, fewer 429s)")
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
           "--config_file_path", str(_config(evals / "test_config.json")), "--num_runs", str(args.num_runs),
           "--parallelism", str(args.parallelism), "--print_detailed_results"]
    if args.storage:
        cmd += ["--eval_storage_uri", args.storage]
    # submit_claim asks a human to approve claims over CONFIRM_ABOVE_USD, and `adk eval` can't answer that pause: the
    # turn would end with no reply. The pause is deterministic and covered by the offline tests, so evals lift the
    # threshold and judge the model's own decisions instead. The ceiling plugin still applies (docs/evaluation.md).
    env = tree_env(tree, {"CONFIRM_ABOVE_USD": os.getenv("EVAL_CONFIRM_ABOVE_USD", "1000000000")})
    run(cmd, cwd=ROOT, env=env)  # non-zero exit propagates: this is the CI gate


if __name__ == "__main__":
    main()
