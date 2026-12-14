# @file 4
"""Day 4: expose the parts agent over A2A and consume it as a tool."""
from __future__ import annotations

from types import SimpleNamespace

import httpx

from google.adk.tools import AgentTool
from parts_agent import agent as parts
from warranty_claim import remote
from warranty_claim.config import Settings


async def test_parts_agent_serves_an_agent_card():
    app = parts.a2a_app
    assert app is not None, "a2a_app must be built with to_a2a()"
    lifespan_app = getattr(app, "app", app)  # unwrap OpenTelemetry middleware if present
    async with lifespan_app.router.lifespan_context(lifespan_app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get(remote.AGENT_CARD_PATH)
    assert resp.status_code == 200
    card = resp.json()
    assert card["name"] == "parts_lookup"
    assert {s["name"] for s in card.get("skills", [])} or card.get("description")


def test_parts_tool_wraps_remote_agent():
    tool = remote.parts_lookup_tool(Settings(tenant="oem-test"))
    assert isinstance(tool, AgentTool)
    assert tool.agent.name == "parts_lookup"


def test_tenant_metadata_forwards_identity():
    ctx = SimpleNamespace(user_id="dealer-7", session=SimpleNamespace(id="s-1"))
    meta = remote.tenant_metadata(ctx, None, tenant="oem-test")
    assert meta == {"tenant_id": "oem-test", "user_id": "dealer-7", "session_id": "s-1"}


def test_parts_agent_caps_tool_calls_per_request(monkeypatch):
    from parts_agent.agent import root_agent, tool_budget

    monkeypatch.setenv("PARTS_MAX_TOOL_CALLS", "3")
    ctx = type("Ctx", (), {"state": {}})()
    results = [tool_budget(None, {}, ctx) for _ in range(5)]
    assert results[:3] == [None, None, None]
    assert all("limit" in r["error"] for r in results[3:])
    assert root_agent.before_tool_callback is tool_budget
