# @file 8
"""Day 8: spans for one claim turn, audit records joined to traces, W3C propagation helpers."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from google.adk.runners import InMemoryRunner

from fakes import call, run_turn, say, script
from platform_kit.plugins import AUDIT_LOGGER
from platform_kit.telemetry import init_telemetry
from warranty_claim import agent as desk


def _spans(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


async def test_turn_produces_agent_and_tool_spans_with_trace_ids_in_audit(caplog):
    trace_file = Path(os.environ["TRACE_FILE"])
    trace_file.unlink(missing_ok=True)
    init_telemetry("warranty-claim-test")
    caplog.set_level(logging.INFO, logger=AUDIT_LOGGER)
    app = desk.build_app()
    script(app.root_agent, call("submit_claim", vin="SAMPLE00000000001", component="transmission",
                                amount_usd=500.0, labor_opcode="TR-210"), say("Done."))
    await run_turn(InMemoryRunner(app=app), "submit")

    spans = _spans(trace_file)
    names = {s["name"] for s in spans}
    assert "invoke_agent warranty_desk" in names
    assert "execute_tool submit_claim" in names
    assert "call_llm" not in names, "schema v2 has no call_llm span"

    audit = [json.loads(r.message) for r in caplog.records if r.name == AUDIT_LOGGER]
    tool_call = next(r for r in audit if r["kind"] == "tool_call")
    assert tool_call["trace_id"] in {s["trace_id"] for s in spans}, "audit records must join to the trace"


def test_prompt_content_is_off_by_default():
    init_telemetry("warranty-claim-test")
    assert os.environ["ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS"] == "false"


def test_httpx_is_instrumented_for_outbound_traceparent():
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

    init_telemetry("warranty-claim-test")
    assert HTTPXClientInstrumentor().is_instrumented_by_opentelemetry
