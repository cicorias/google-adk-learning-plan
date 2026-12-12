# @file 2
"""Deterministic claim adjudication as a graph Workflow.

    parse (LLM) -> enrich -> (coverage_check || fraud_signals) -> checks (join) -> decide
        decide --AUTO--> approve
        decide --DENY--> deny
        decide --REVIEW--> adjuster_review (pauses for a human) -> handle_review --approved/rejected-->
"""
from __future__ import annotations

from typing import Any

from google.adk import Agent, Event, Workflow
from google.adk.apps import App, ResumabilityConfig
from google.adk.events import RequestInput
from google.adk.workflow import JoinNode

from dms_mcp import data
from warranty_claim.config import Settings
from warranty_claim.schemas import ClaimDraft

AUTO_APPROVE_MAX_MILES = 50000


def parse_claim_agent(model: str) -> Agent:
    return Agent(
        name="parse_claim",
        model=model,
        instruction="Extract the warranty claim fields from the dealer's message. Use null for missing fields.",
        output_schema=ClaimDraft,
    )


def enrich(node_input: ClaimDraft) -> Event:
    """Join the draft with DMS data and keep the result in state for later nodes."""
    draft = ClaimDraft.model_validate(node_input)
    vehicle = data.get_vehicle(draft.vin or "")
    claim = {**draft.model_dump(), "vehicle": vehicle,
             "mileage": draft.mileage if draft.mileage is not None else vehicle.get("mileage")}
    return Event(state={"claim": claim}, output=claim)


def coverage_check(node_input: dict) -> dict:
    return data.check_coverage(node_input.get("vin") or "", node_input.get("component") or "",
                               int(node_input.get("mileage") or 0))


def fraud_signals(node_input: dict) -> dict:
    """Toy heuristics: odometer lower than the DMS record, unknown VIN, no supporting repair order."""
    flags = []
    dms_miles = node_input.get("vehicle", {}).get("mileage")
    if dms_miles is not None and int(node_input.get("mileage") or 0) < int(dms_miles) - 1000:
        flags.append("odometer below DMS record")
    if "error" in node_input.get("vehicle", {}):
        flags.append("unknown VIN")
    if not data.get_service_history(node_input.get("vin") or ""):
        flags.append("no repair order on file")
    return {"score": min(1.0, 0.4 * len(flags)), "flags": flags}


# @lab 2 Create a JoinNode named "checks" that waits for coverage_check and fraud_signals.
# Module level on purpose: like the node functions it is a stateless definition, and the YAML graph (day 10)
# refers to it by dotted name. Workflow copies the nodes it is given, so sharing it between graphs is safe.
checks = JoinNode(name="checks")
# @end


def decide(node_input: dict[str, Any], claim: dict) -> Event:
    """Route on the joined results. `claim` is injected from state by parameter name."""
    # @lab 2 Return Event(route="DENY" | "AUTO" | "REVIEW", output=...) from coverage, fraud score and mileage.
    coverage, fraud = node_input["coverage_check"], node_input["fraud_signals"]
    if not coverage.get("covered"):
        route = "DENY"
    elif fraud["score"] < 0.5 and int(claim.get("mileage") or 0) <= AUTO_APPROVE_MAX_MILES:
        route = "AUTO"
    else:
        route = "REVIEW"
    return Event(route=route, state={"coverage": coverage, "fraud": fraud},
                 output={"route": route, "coverage": coverage, "fraud": fraud})
    # @stub
    #| return Event(route="REVIEW", output=node_input)
    # @end


def approve(claim: dict) -> Event:
    return Event(message=f"Claim for {claim.get('vin')} ({claim.get('component')}) approved.",
                 output={"status": "APPROVED", "vin": claim.get("vin")})


def deny(claim: dict, coverage: dict | None = None) -> Event:
    reason = (coverage or {}).get("reason", "rejected by adjuster")
    return Event(message=f"Claim for {claim.get('vin')} denied: {reason}.",
                 output={"status": "DENIED", "vin": claim.get("vin"), "reason": reason})


def adjuster_review(claim: dict, fraud: dict) -> Any:
    # @lab 2 Pause for a human adjuster with RequestInput; their reply becomes handle_review's node_input.
    yield RequestInput(message=(f"Adjuster review needed for {claim.get('vin')} ({claim.get('component')}, "
                                f"{claim.get('mileage')} mi). Flags: {fraud.get('flags') or 'none'}. "
                                "Reply 'approve' or 'reject'."))
    # @stub
    #| yield Event(message="TODO: ask the adjuster")
    # @end


def handle_review(node_input: Any) -> Event:
    text = node_input.get("text", "") if isinstance(node_input, dict) else str(node_input)
    return Event(route="approved" if text.strip().lower().startswith("approve") else "rejected")


def build_app(settings: Settings | None = None) -> App:
    """Build a fresh claim_flow App (resumable, so a paused adjuster review survives restarts)."""
    settings = settings or Settings()
    parse_claim = parse_claim_agent(settings.model)
    root_agent = Workflow(
        name="claim_flow",
        description=("Adjudicates a warranty claim: parse, enrich, parallel checks, then approve, deny or ask "
                     "an adjuster."),
        edges=[
            # @lab 2 Wire the graph: START -> parse -> enrich -> fan out to both checks -> join -> decide, then routes.
            ("START", parse_claim, enrich, (coverage_check, fraud_signals), checks, decide),
            (decide, {"AUTO": approve, "DENY": deny, "REVIEW": adjuster_review}),
            (adjuster_review, handle_review),
            (handle_review, {"approved": approve, "rejected": deny}),
            # @stub
            #| ("START", parse_claim, enrich),
            # @end
        ],
    )
    return App(name="claim_flow", root_agent=root_agent, resumability_config=ResumabilityConfig(is_resumable=True))


app = build_app()
root_agent = app.root_agent
