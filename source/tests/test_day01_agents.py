# @file 1
"""Day 1: the agent tree, the App, structured extraction into state."""
from __future__ import annotations

import pytest
from google.adk.apps import App
from google.adk.runners import InMemoryRunner

from fakes import as_json, call, find_agent, run_turn, say, script
from warranty_claim import agent as desk
from warranty_claim.config import Settings
from warranty_claim.schemas import ClaimDraft


@pytest.fixture
def app() -> App:
    return desk.build_app()


def test_module_exports_app_and_root_agent_for_adk_loaders():
    assert isinstance(desk.app, App)
    assert desk.app.name == "warranty_claim"
    assert desk.app.root_agent is desk.root_agent


def test_build_app_returns_a_fresh_tree_each_time():
    a, b = desk.build_app(), desk.build_app()
    assert a.root_agent is not b.root_agent
    assert find_agent(a.root_agent, "claim_intake") is not find_agent(b.root_agent, "claim_intake")


def test_settings_are_injected_not_read_at_import():
    app = desk.build_app(Settings(model="gemini-test-model"))
    assert app.root_agent.model == "gemini-test-model"
    assert find_agent(app.root_agent, "claim_intake").model == "gemini-test-model"


def test_settings_read_the_environment_when_constructed(monkeypatch):
    monkeypatch.setenv("WARRANTY_MODEL", "gemini-from-env")
    assert Settings().model == "gemini-from-env"


def test_claim_intake_is_single_turn_with_schema(app):
    intake = find_agent(app.root_agent, "claim_intake")
    assert intake is not None, "claim_intake must be reachable from the root agent"
    assert intake.mode == "single_turn"
    assert intake.output_schema is ClaimDraft
    assert intake.output_key == "claim_draft"


async def test_intake_writes_claim_draft_to_state(app):
    intake = find_agent(app.root_agent, "claim_intake")
    script(app.root_agent, call("claim_intake", request="2024 Sedan X, VIN SAMPLE00000000001, harsh shift at 42k"),
           say("Got it. I have a draft."))
    script(intake, as_json({"vin": "SAMPLE00000000001", "mileage": 42000, "component": "transmission",
                            "symptom": "harsh 2-3 shift", "dtc_codes": ["P0730"]}))
    runner = InMemoryRunner(app=app)
    events, sid = await run_turn(runner, "Sedan X SAMPLE00000000001 harsh 2-3 shift, 42k miles, P0730")
    session = await runner.session_service.get_session(app_name=runner.app_name, user_id="dealer-1", session_id=sid)
    draft = session.state.get("claim_draft")
    assert draft and draft["vin"] == "SAMPLE00000000001" and draft["dtc_codes"] == ["P0730"]
