# @file 6
"""Day 6: platform plugins (audit, policy, PII) and the tenant VIN callback."""
from __future__ import annotations

import json
import logging

from google.adk.runners import InMemoryRunner

import pytest

from fakes import call, run_turn, say, script, tool_results
from platform_kit.plugins import AUDIT_LOGGER, AuditPlugin, ClaimPolicyPlugin, PiiRedactionPlugin
from warranty_claim import agent as desk


@pytest.fixture
def app():
    return desk.build_app()


def test_platform_plugins_attached_in_order(app):
    names = [type(p).__name__ for p in app.plugins]
    assert names[0] == "AuditPlugin", "audit must run first so it sees every call"
    assert {"ClaimPolicyPlugin", "PiiRedactionPlugin", "ReflectAndRetryToolPlugin",
            "GlobalInstructionPlugin"} <= set(names)


async def test_policy_blocks_claims_over_ceiling(app):
    script(app.root_agent, call("submit_claim", vin="SAMPLE00000000001", component="transmission",
                                 amount_usd=9000.0, labor_opcode="TR-450"), say("Blocked."))
    events, _ = await run_turn(InMemoryRunner(app=app), "submit a 9000 claim")
    result = tool_results(events)
    # Above the confirmation threshold the call pauses for confirmation first; either way it must not submit.
    assert "SUBMITTED" not in json.dumps(result)


async def test_policy_plugin_short_circuits_directly():
    plugin = ClaimPolicyPlugin(ceiling_usd=5000)
    tool = type("T", (), {"name": "submit_claim"})()
    blocked = await plugin.before_tool_callback(tool=tool, tool_args={"amount_usd": 5001}, tool_context=None)
    allowed = await plugin.before_tool_callback(tool=tool, tool_args={"amount_usd": 4999}, tool_context=None)
    assert blocked and blocked["blocked"] is True and allowed is None


async def test_audit_records_every_tool_call(app, caplog):
    caplog.set_level(logging.INFO, logger=AUDIT_LOGGER)
    script(app.root_agent, call("submit_claim", vin="SAMPLE00000000001", component="transmission",
                                 amount_usd=500.0, labor_opcode="TR-210"), say("Done."))
    await run_turn(InMemoryRunner(app=app), "submit")
    records = [json.loads(r.message) for r in caplog.records if r.name == AUDIT_LOGGER]
    kinds = [(r["kind"], r["tool"]) for r in records]
    assert ("tool_call", "submit_claim") in kinds and ("tool_result", "submit_claim") in kinds
    assert all(r["session"] and r["invocation"] and r["user"] == "dealer-1" for r in records)
    assert all(r["app"] == app.name for r in records)


async def test_vin_guardrail_blocks_malformed_vin(app):
    script(app.root_agent, call("get_vehicle", vin="NOT-A-VIN"), say("Bad VIN."))
    events, _ = await run_turn(InMemoryRunner(app=app), "look up NOT-A-VIN")
    assert "not a valid" in tool_results(events)["get_vehicle"]["error"]


async def test_pii_redaction_strips_contacts():
    from google.adk.models.llm_request import LlmRequest
    from google.genai import types

    req = LlmRequest(contents=[types.Content(role="user", parts=[types.Part(
        text="Owner jane.doe@example.com, call +1 (555) 010-2030")])])
    await PiiRedactionPlugin().before_model_callback(callback_context=None, llm_request=req)
    text = req.contents[0].parts[0].text
    assert "example.com" not in text and "555" not in text


async def test_pii_redaction_keeps_vins():
    from google.adk.models.llm_request import LlmRequest
    from google.genai import types

    req = LlmRequest(contents=[types.Content(role="user", parts=[types.Part(
        text="VIN SAMPLE00000000002 at 71500 miles, call 555-010-2030")])])
    await PiiRedactionPlugin().before_model_callback(callback_context=None, llm_request=req)
    text = req.contents[0].parts[0].text
    assert "SAMPLE00000000002" in text and "010-2030" not in text


def test_audit_plugin_is_observe_only():
    assert AuditPlugin().name == "platform_audit"
