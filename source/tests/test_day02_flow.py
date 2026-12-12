# @file 2
"""Day 2: the claim graph routes AUTO / DENY / REVIEW and pauses for an adjuster."""
from __future__ import annotations

import pytest
from google.adk.runners import InMemoryRunner
from google.genai import types

from claim_flow import agent as flow
from fakes import as_json, find_agent, run_turn, script


def _draft(vin: str, mileage: int, component: str) -> types.Part:
    return as_json({"vin": vin, "mileage": mileage, "component": component, "symptom": "x", "dtc_codes": []})


@pytest.fixture
def app():
    return flow.build_app()


def _outputs(events):
    return [e.output for e in events if isinstance(e.output, dict)]


@pytest.mark.parametrize("vin,miles,component,route", [
    ("SAMPLE00000000001", 42000, "transmission", "AUTO"),
    ("SAMPLE00000000002", 71500, "transmission", "DENY"),
    ("SAMPLE00000000002", 71500, "catalytic converter", "REVIEW"),
])
async def test_routes(app, vin, miles, component, route):
    script(find_agent(app.root_agent, "parse_claim"), _draft(vin, miles, component))
    events, _ = await run_turn(InMemoryRunner(app=app), f"{vin} {component} {miles}")
    routes = [o["route"] for o in _outputs(events) if "route" in o]
    assert routes == [route]


async def test_parallel_checks_are_joined(app):
    script(find_agent(app.root_agent, "parse_claim"), _draft("SAMPLE00000000001", 42000, "transmission"))
    events, _ = await run_turn(InMemoryRunner(app=app), "claim")
    joined = [o for o in _outputs(events) if {"coverage_check", "fraud_signals"} <= o.keys()]
    assert joined, "the join node should emit both check results keyed by node name"


async def test_adjuster_review_pauses_and_resumes(app):
    script(find_agent(app.root_agent, "parse_claim"), _draft("SAMPLE00000000002", 71500, "catalytic converter"))
    runner = InMemoryRunner(app=app)
    events, sid = await run_turn(runner, "CEL on Crossover Y")
    asks = [fc for e in events for fc in (e.get_function_calls() or []) if fc.name == "adk_request_input"]
    assert asks, "REVIEW must pause with RequestInput (seen by clients as an adk_request_input call)"
    reply = types.Content(role="user", parts=[types.Part(function_response=types.FunctionResponse(
        id=asks[0].id, name="adk_request_input", response={"text": "approve"}))])
    resumed = [e async for e in runner.run_async(user_id="dealer-1", session_id=sid, new_message=reply)]
    assert {"status": "APPROVED", "vin": "SAMPLE00000000002"} in _outputs(resumed)
