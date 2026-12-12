# @file 10
"""Day 10: YAML agents and graphs load; model routing returns the right model types."""
from __future__ import annotations

from pathlib import Path

from google.adk import Workflow
from google.adk.agents import LlmAgent, config_agent_utils
from google.adk.runners import InMemoryRunner

from fakes import as_json, find_agent, run_turn, script

AGENTS = Path(__file__).resolve().parent.parent / "agents"


def test_yaml_desk_loads_with_factory_toolsets_and_agent_tool():
    root = config_agent_utils.from_config(str(AGENTS / "warranty_claim_yaml" / "root_agent.yaml"))
    assert isinstance(root, LlmAgent) and root.name == "warranty_desk_yaml"
    kinds = {type(t).__name__ for t in root.tools}
    assert {"McpToolset", "OpenAPIToolset", "FunctionTool", "AgentTool"} <= kinds
    intake = find_agent(root, "claim_intake")
    assert intake.name == "claim_intake" and intake.output_key == "claim_draft"
    assert intake.output_schema.__name__ == "ClaimDraft"


async def test_yaml_workflow_routes_like_the_python_one():
    wf = config_agent_utils.from_config(str(AGENTS / "claim_flow_yaml" / "root_agent.yaml"))
    assert isinstance(wf, Workflow)
    script(find_agent(wf, "parse_claim"), as_json({"vin": "SAMPLE00000000001", "mileage": 42000,
                                                   "component": "transmission", "symptom": "x", "dtc_codes": []}))
    events, _ = await run_turn(InMemoryRunner(agent=wf, app_name="claim_flow_yaml"), "claim")
    routes = [e.output["route"] for e in events if isinstance(e.output, dict) and "route" in e.output]
    assert routes == ["AUTO"]


def test_model_routing(monkeypatch):
    from google.adk.models import FallbackModel
    from google.adk.models.lite_llm import LiteLlm
    from platform_kit.models import resolve_model

    monkeypatch.delenv("MODEL_FALLBACK", raising=False)
    monkeypatch.setenv("MODEL_REASONING", "claude-sonnet-4-6")
    assert resolve_model("reasoning") == "claude-sonnet-4-6"          # native Claude on Vertex via the registry
    monkeypatch.setenv("MODEL_REASONING", "litellm:anthropic/claude-sonnet-4-6")
    assert isinstance(resolve_model("reasoning"), LiteLlm)
    monkeypatch.setenv("MODEL_FALLBACK", "claude-sonnet-4-6")
    assert isinstance(resolve_model("fast"), FallbackModel)


def test_platform_model_class_overrides_the_use_case_default(monkeypatch):
    from platform_kit import models
    from warranty_claim import agent as desk
    from warranty_claim.config import Settings

    monkeypatch.delenv("MODEL_FALLBACK", raising=False)
    monkeypatch.delenv("MODEL_FAST", raising=False)
    assert models.resolve_model("fast", default="gemini-use-case") == "gemini-use-case"
    monkeypatch.setenv("MODEL_FAST", "gemini-platform")
    assert desk.build_app(Settings(model="gemini-use-case")).root_agent.model == "gemini-platform"
    assert models.FAST == "gemini-platform", "FAST is resolved when looked up, not at import"


def test_native_claude_string_resolves_to_claude_class():
    from google.adk.models import Claude, LLMRegistry

    assert LLMRegistry.resolve("claude-sonnet-4-6") is Claude
