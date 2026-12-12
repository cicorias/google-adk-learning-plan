# @file 5
"""Day 5: state scopes, artifacts and memory around a claim submission."""
from __future__ import annotations

from google.adk.runners import InMemoryRunner

from fakes import call, run_turn, say, script, tool_results
from warranty_claim import agent as desk

SUBMIT = dict(vin="SAMPLE00000000001", component="transmission", amount_usd=812.0, labor_opcode="TR-210")


async def _submit_once():
    app = desk.build_app()
    script(app.root_agent, call("submit_claim", **SUBMIT), say("Submitted."))
    runner = InMemoryRunner(app=app)
    events, sid = await run_turn(runner, "submit it")
    session = await runner.session_service.get_session(app_name=runner.app_name, user_id="dealer-1",
                                                       session_id=sid)
    return runner, events, session


async def test_state_scopes_are_seeded_and_updated():
    _, events, session = await _submit_once()
    result = tool_results(events)["submit_claim"]
    assert result["status"] == "SUBMITTED"
    assert session.state["user:dealer_id"]
    assert session.state["app:labor_rate_usd"] > 0
    assert session.state["user:claim_count"] == 1
    assert session.state["last_claim_id"] == result["claim_id"]


async def test_claim_saved_as_versioned_artifact():
    runner, events, session = await _submit_once()
    claim_id = tool_results(events)["submit_claim"]["claim_id"]
    keys = await runner.artifact_service.list_artifact_keys(app_name=runner.app_name, user_id="dealer-1",
                                                            session_id=session.id)
    assert f"claim-{claim_id}.json" in keys


async def test_submitted_claim_is_searchable_in_memory():
    runner, _, _ = await _submit_once()
    found = await runner.memory_service.search_memory(app_name=runner.app_name, user_id="dealer-1",
                                                      query="submitted")
    assert found.memories, "remember_claims should copy the session into the memory service"


def test_app_compacts_events():
    cfg = desk.build_app().events_compaction_config
    assert cfg is not None and cfg.compaction_interval >= 2
