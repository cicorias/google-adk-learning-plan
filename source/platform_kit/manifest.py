# @file 11
"""Manifest -> ADK App. The platform's half of the contract: tenants submit a bundle, the platform builds the App.

    bundle/
      manifest.yaml          (this schema)
      agents/*.yaml          (ADK YAML agents, without platform tools)
      evals/                 (eval set + config for the promotion gate)
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

TREE = Path(__file__).resolve().parent.parent


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Metadata(_Strict):
    tenant: str = Field(pattern=r"^[a-z][a-z0-9-]{1,30}$")
    name: str = Field(pattern=r"^[a-z][a-z0-9-]{1,40}$")
    version: str
    owner: str


class Scaling(_Strict):
    min: int = Field(0, ge=0, le=100)
    max: int = Field(5, ge=1, le=1000)
    concurrency: int = Field(20, ge=1, le=1000)


class Flight(_Strict):
    tag: str = "canary"
    percent: int = Field(10, ge=0, le=100)


class Runtime(_Strict):
    target: Literal["cloud-run", "agent-runtime", "gke"] = "cloud-run"
    region: str = "us-central1"
    scaling: Scaling = Scaling()
    flight: Flight = Flight()


class Models(_Strict):
    default: Literal["fast", "reasoning"] = "fast"
    overrides: dict[str, Literal["fast", "reasoning"]] = {}


class ToolRef(_Strict):
    name: str
    type: Literal["mcp", "openapi"]
    ref: str = Field(pattern=r"^catalog://(mcp|openapi)/[a-z0-9-]+$")
    filter: list[str] | None = None


class A2aRef(_Strict):
    name: str = Field(pattern=r"^[a-z_][a-z0-9_]*$")
    ref: str = Field(pattern=r"^catalog://a2a/[a-z0-9-]+$")
    mode: Literal["tool", "sub_agent"] = "tool"


class State(_Strict):
    sessions: Literal["durable", "ephemeral"] = "durable"
    memory: Literal["in-memory", "memory-bank"] = "in-memory"
    artifacts: Literal["gcs", "in-memory"] = "gcs"


class Policies(_Strict):
    guardrails: list[Literal["claim_ceiling", "pii_redaction", "tool_call_retry", "model_armor",
                             "tool_call_integrity"]] = []
    claim_ceiling_usd: float = 5000
    audit: Literal["full"] = "full"                      # not optional on this platform
    content_capture: Literal["none", "events"] = "none"
    max_llm_calls: int = Field(25, ge=1, le=500)


class Eval(_Strict):
    sets: list[str]
    config: str
    num_runs: int = Field(3, ge=1, le=20)
    gate: Literal["required"] = "required"               # every use case must pass its evals


class Manifest(_Strict):
    apiVersion: Literal["agentplatform.example.com/v1alpha1"]
    kind: Literal["UseCase"]
    metadata: Metadata
    runtime: Runtime = Runtime()
    models: Models = Models()
    agents: dict[Literal["root"], str]
    tools: list[ToolRef] = []
    a2a: list[A2aRef] = []
    state: State = State()
    policies: Policies = Policies()
    eval: Eval

    @field_validator("tools")
    @classmethod
    def _unique_tools(cls, v: list[ToolRef]) -> list[ToolRef]:
        names = [t.name for t in v]
        if len(names) != len(set(names)):
            raise ValueError("tool names must be unique")
        return v

    @property
    def app_name(self) -> str:
        """Tenant-qualified ADK app name: app: state and sessions are scoped by app name, not tenant."""
        return f"{self.metadata.tenant}__{self.metadata.name}".replace("-", "_")


def load_manifest(path: str | os.PathLike[str]) -> tuple[Manifest, Path]:
    path = Path(path).resolve()
    manifest = Manifest.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    bundle = path.parent
    for rel in [manifest.agents["root"], *manifest.eval.sets, manifest.eval.config]:
        if not (bundle / rel).is_file():
            raise FileNotFoundError(f"manifest references missing file: {rel}")
    from platform_kit import catalog

    for ref in [t.ref for t in manifest.tools] + [a.ref for a in manifest.a2a]:
        catalog.entry(ref)  # raises if the catalog has no such entry
    return manifest, bundle


def _walk_agents(node: Any):
    yield node
    for child in getattr(node, "sub_agents", []) or []:
        yield from _walk_agents(child)
    for tool in getattr(node, "tools", []) or []:
        if getattr(tool, "agent", None) is not None:
            yield from _walk_agents(tool.agent)


def build_app(manifest_path: str | os.PathLike[str]):
    """Validate the manifest and return a ready App with platform tools, A2A agents, models and plugins."""
    from google.adk.agents import LlmAgent, config_agent_utils
    from google.adk.apps import App

    from platform_kit import catalog, policies
    from platform_kit.models import resolve_model

    manifest, bundle = load_manifest(manifest_path)
    for p in (str(TREE), str(TREE / "agents")):       # tenant code referenced by the YAML (warranty_claim.*)
        if p not in sys.path:
            sys.path.insert(0, p)
    root = config_agent_utils.from_config(str(bundle / manifest.agents["root"]))

    # @lab 11 Models are platform policy: set every LlmAgent's model from manifest.models (default + overrides).
    for agent in _walk_agents(root):
        if isinstance(agent, LlmAgent):
            agent.model = resolve_model(manifest.models.overrides.get(agent.name, manifest.models.default))
    # @end

    # @lab 11 Inject catalog toolsets (manifest.tools) and A2A agents (manifest.a2a) into the root agent.
    headers = catalog.tenant_headers(manifest)
    extra_tools = [catalog.toolset(t, headers) for t in manifest.tools]
    extra_tools += [catalog.a2a_tool(a, manifest) for a in manifest.a2a if a.mode == "tool"]
    root.tools = [*root.tools, *extra_tools]
    root.sub_agents = [*root.sub_agents, *[catalog.a2a_agent(a, manifest) for a in manifest.a2a
                                           if a.mode == "sub_agent"]]
    # @end

    os.environ.setdefault("ADK_MAX_LLM_CALLS", str(manifest.policies.max_llm_calls))
    if manifest.policies.content_capture == "none":
        os.environ["ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS"] = "false"
        os.environ["ADK_TELEMETRY_IGNORE_RUN_CONFIG"] = "1"
    # @lab 11 Return the App: tenant-qualified name, platform plugins from policies.plugins_for(manifest).
    return App(name=manifest.app_name, root_agent=root, plugins=policies.plugins_for(manifest))
    # @stub
    #| return App(name=manifest.app_name, root_agent=root)
    # @end
