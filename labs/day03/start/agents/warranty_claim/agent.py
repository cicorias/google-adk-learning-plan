"""Warranty desk: the conversational entry point dealers use to file warranty claims."""
from __future__ import annotations

from google.adk import Agent
from google.adk.apps import App
from google.adk.tools import AgentTool

from .schemas import ClaimDraft
from .config import MODEL

REASONING_MODEL = MODEL
from .tools import dms_toolset, labor_toolset, submit_claim_tool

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
    # TODO(lab 3): Tell the model how to use the DMS, labor-time and submit tools.
    "Confirm the VIN, component, amount and labor operation with the advisor before submitting.",
]


def build_tools() -> list:
    tools: list = []
    # TODO(lab 3): Add the DMS MCP toolset, the labor OpenAPI toolset, submit_claim_tool and AgentTool(coverage_explainer).
    return tools


root_agent = Agent(
    name="warranty_desk",
    model=MODEL,
    instruction="\n".join(INSTRUCTION_PARTS),
    tools=build_tools(),
    # TODO(lab 3): claim_intake stays a sub-agent; coverage_explainer moved to tools (AgentTool).
    sub_agents=[claim_intake, coverage_explainer],
)

app = App(
    name="warranty_claim",
    root_agent=root_agent,
)
