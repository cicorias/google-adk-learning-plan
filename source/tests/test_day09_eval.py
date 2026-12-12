# @file 9
"""Day 9: eval set and config are valid, code executor wired, platform static checks pass."""
from __future__ import annotations

from pathlib import Path

from google.adk.code_executors import BuiltInCodeExecutor, UnsafeLocalCodeExecutor
from google.adk.evaluation.eval_config import EvalConfig
from google.adk.evaluation.eval_set import EvalSet

from fakes import find_agent
from warranty_claim import agent as desk

EVALS = Path(desk.__file__).parent / "evals"


def test_eval_set_is_valid_and_expects_coverage_before_submit():
    evalset = EvalSet.model_validate_json((EVALS / "core.evalset.json").read_text())
    assert len(evalset.eval_cases) >= 3
    happy = next(c for c in evalset.eval_cases if c.eval_id == "happy_path_transmission")
    tools = [t.name for inv in happy.conversation for t in inv.intermediate_data.tool_uses]
    assert tools.index("check_coverage") < tools.index("submit_claim")
    assert any(c.conversation_scenario for c in evalset.eval_cases), "include one simulated-user case"


def test_eval_config_gates_trajectory_in_order():
    cfg = EvalConfig.model_validate_json((EVALS / "test_config.json").read_text())
    traj = cfg.criteria["tool_trajectory_avg_score"]
    traj = traj if isinstance(traj, dict) else traj.model_dump()
    assert traj["threshold"] == 1.0 and str(traj["match_type"]).upper().endswith("IN_ORDER")


def test_labor_estimator_uses_sandboxed_executor():
    est = find_agent(desk.build_app().root_agent, "labor_estimator")
    assert isinstance(est.code_executor, BuiltInCodeExecutor)
    assert not isinstance(est.code_executor, UnsafeLocalCodeExecutor)


def test_no_unsafe_executor_anywhere_in_tree():
    agents_dir = Path(desk.__file__).resolve().parents[1]
    offenders = [p for p in agents_dir.rglob("*.py") if "UnsafeLocalCodeExecutor" in p.read_text(encoding="utf-8")]
    assert not offenders, f"UnsafeLocalCodeExecutor is banned on the platform: {offenders}"
