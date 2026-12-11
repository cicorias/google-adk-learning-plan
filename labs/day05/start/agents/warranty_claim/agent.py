"""Warranty desk: the conversational entry point dealers use to file warranty claims."""
from __future__ import annotations

from google.adk import Agent
from google.adk.apps import App
from google.adk.tools import AgentTool
from google.adk.apps.app import EventsCompactionConfig
from google.adk.tools import load_artifacts, preload_memory

from .schemas import ClaimDraft
from .config import MODEL

REASONING_MODEL = MODEL
from .tools import dms_toolset, labor_toolset, submit_claim_tool
from .remote import parts_lookup_tool
from .callbacks import remember_claims, seed_state

coverage_explainer = Agent(
    name="coverage_explainer",
    model=REASONING_MODEL,
    description="Explains warranty coverage terms (powertrain, basic, emissions) in plain language.",
    instruction=("Explain warranty coverage plainly and briefly. Never promise that a claim will be approved; "
                 "approval depends on the coverage check and OEM review."),
)

claim_intake = Agent(
    name="claim_intake",
    model=MODEL,
    mode="single_turn",
    description="Extracts VIN, mileage, component, symptom and DTC codes from a dealer's message.",
    instruction="Extract the claim fields from the message. Use null for anything that is not stated.",
    output_schema=ClaimDraft,
    output_key="claim_draft",
)


INSTRUCTION_PARTS = [
    "You help dealership service advisors file warranty claims for vehicles.",
    "Use claim_intake to turn the advisor's message into a structured draft. Current draft: {claim_draft?}",
    "Before discussing coverage, look the vehicle up in the DMS (get_vehicle, get_service_history).",
    "Always call check_coverage before submit_claim, and never submit a claim that is not covered.",
    "Find the labor operation and hours with the labor-times tools; use coverage_explainer for plan questions.",
    "Use parts_lookup to map diagnostic codes to the failed part, its price and availability.",
    # TODO(lab 5): Mention dealer context and memory.
    "Confirm the VIN, component, amount and labor operation with the advisor before submitting.",
]


def build_tools() -> list:
    tools: list = []
    tools += [dms_toolset(), labor_toolset(), submit_claim_tool, AgentTool(agent=coverage_explainer)]
    tools.append(parts_lookup_tool())
    # TODO(lab 5): Add preload_memory (recall past claims) and load_artifacts (read saved claim files).
    return tools


root_agent = Agent(
    name="warranty_desk",
    model=MODEL,
    instruction="\n".join(INSTRUCTION_PARTS),
    tools=build_tools(),
    sub_agents=[claim_intake],
    # TODO(lab 5): Register the state-seeding and memory callbacks.
)

app = App(
    name="warranty_claim",
    root_agent=root_agent,
    # TODO(lab 5): Compact long conversations: summarize every 5 invocations, keep 1 overlapping.
)
