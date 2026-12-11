"""Warranty desk: the conversational entry point dealers use to file warranty claims."""
from __future__ import annotations

from google.adk import Agent
from google.adk.apps import App

from .schemas import ClaimDraft
from .config import MODEL

REASONING_MODEL = MODEL

coverage_explainer = Agent(
    name="coverage_explainer",
    model=REASONING_MODEL,
    description="Explains warranty coverage terms (powertrain, basic, emissions) in plain language.",
    instruction=("Explain warranty coverage plainly and briefly. Never promise that a claim will be approved; "
                 "approval depends on the coverage check and OEM review."),
)

# TODO(lab 1): Create claim_intake: a single_turn agent that extracts a ClaimDraft (output_schema) into state["claim_draft"].
claim_intake = Agent(name="claim_intake", model=MODEL, instruction="Not implemented yet.")


INSTRUCTION_PARTS = [
    "You help dealership service advisors file warranty claims for vehicles.",
    "Use claim_intake to turn the advisor's message into a structured draft. Current draft: {claim_draft?}",
    "Transfer to coverage_explainer when the advisor asks what a warranty plan covers.",
    "Confirm the VIN, component, amount and labor operation with the advisor before submitting.",
]


def build_tools() -> list:
    tools: list = []
    return tools


root_agent = Agent(
    name="warranty_desk",
    model=MODEL,
    instruction="\n".join(INSTRUCTION_PARTS),
    tools=build_tools(),
    sub_agents=[claim_intake, coverage_explainer],
)

app = App(
    name="warranty_claim",
    root_agent=root_agent,
)
