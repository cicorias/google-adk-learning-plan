# @file 11
"""Capstone: the manifest validates, compiles to an App with platform tools/plugins, and serves over HTTP."""
from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from platform_kit import policies
from platform_kit.manifest import Manifest, build_app, load_manifest

TREE = Path(__file__).resolve().parent.parent
MANIFEST = TREE / "usecases" / "warranty-claim" / "manifest.yaml"


def test_manifest_is_valid_and_tenant_qualified():
    manifest, bundle = load_manifest(MANIFEST)
    assert manifest.app_name == "oem_na__warranty_claim"
    assert (bundle / manifest.eval.config).is_file()


def test_manifest_rejects_unknown_keys_and_optional_audit():
    data = yaml.safe_load(MANIFEST.read_text())
    with pytest.raises(ValidationError):
        Manifest.model_validate({**data, "surprise": True})
    with pytest.raises(ValidationError):
        Manifest.model_validate({**data, "policies": {**data["policies"], "audit": "off"}})


def test_build_app_injects_platform_tools_a2a_and_plugins(monkeypatch):
    monkeypatch.setenv("MODEL_REASONING", "claude-sonnet-4-6")
    app = build_app(MANIFEST)
    root = app.root_agent
    assert app.name == "oem_na__warranty_claim"
    kinds = [type(t).__name__ for t in root.tools]
    assert "McpToolset" in kinds and "OpenAPIToolset" in kinds
    agent_tools = {t.agent.name: t.agent for t in root.tools if type(t).__name__ == "AgentTool"}
    assert {"claim_intake", "coverage_explainer", "parts_lookup"} <= agent_tools.keys()
    assert type(agent_tools["parts_lookup"]).__name__ == "RemoteA2aAgent"
    assert agent_tools["coverage_explainer"].model == "claude-sonnet-4-6"   # manifest override -> reasoning
    plugin_names = [type(p).__name__ for p in app.plugins]
    assert plugin_names[0] == "AuditPlugin" and "ClaimPolicyPlugin" in plugin_names


def test_policy_checks_pass_on_the_bundle():
    assert policies.main([str(MANIFEST)]) == 0


def test_claim_service_lists_the_use_case(monkeypatch):
    from fastapi.testclient import TestClient

    from services import entry

    monkeypatch.setenv("TRACE_FILE", str(TREE / ".traces" / "test-spans.jsonl"))
    client = TestClient(entry.claim_app())
    resp = client.get("/list-apps")
    assert resp.status_code == 200 and "oem_na__warranty_claim" in resp.json()


def test_private_a2a_services_get_an_authenticating_client(monkeypatch):
    from platform_kit import catalog
    from platform_kit.manifest import load_manifest

    monkeypatch.setenv("PARTS_AGENT_URL", "https://parts-abc-uc.a.run.app")
    manifest, _ = load_manifest(MANIFEST)
    agent = catalog.a2a_agent(manifest.a2a[0], manifest)
    assert agent._a2a_client_factory is not None
