"""Warranty desk: the conversational entry point dealers use to file warranty claims."""
from __future__ import annotations

from google.adk import Agent
from google.adk.apps import App
from google.adk.tools import AgentTool
from google.adk.apps.app import EventsCompactionConfig
from google.adk.tools import load_artifacts, preload_memory
from google.adk.code_executors import BuiltInCodeExecutor

from .schemas import ClaimDraft
# TODO(lab 10): Resolve models through platform model classes ("fast", "reasoning") instead of a hard-coded name.
from .config import MODEL

REASONING_MODEL = MODEL
from .tools import dms_toolset, labor_toolset, submit_claim_tool
from .remote import parts_lookup_tool
from .callbacks import remember_claims, seed_state
from .callbacks import validate_vin
from platform_kit.plugins import default_plugins
from .tools import claims_api_toolset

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

labor_estimator = Agent(
    name="labor_estimator",
    model=MODEL,
    description="Computes claim totals: labor hours x labor rate + parts, rounded to cents.",
    instruction=("Compute the claim total with code. Inputs: labor hours, hourly labor rate, list of part prices. "
                 "Return a short breakdown and the total in USD."),
    code_executor=BuiltInCodeExecutor(),
)

INSTRUCTION_PARTS = [
    "You help dealership service advisors file warranty claims for vehicles.",
    "Use claim_intake to turn the advisor's message into a structured draft. Current draft: {claim_draft?}",
    "Before discussing coverage, look the vehicle up in the DMS (get_vehicle, get_service_history).",
    "Always call check_coverage before submit_claim, and never submit a claim that is not covered.",
    "Find the labor operation and hours with the labor-times tools; use coverage_explainer for plan questions.",
    "Use parts_lookup to map diagnostic codes to the failed part, its price and availability.",
    "The dealer is {user:dealer_id?} and the labor rate is {app:labor_rate_usd?} USD/hour. "
    "Past claims for this dealer may appear in memory; mention relevant ones.",
    "Use labor_estimator to compute the claim total before submitting.",
    "Confirm the VIN, component, amount and labor operation with the advisor before submitting.",
]


def build_tools() -> list:
    tools: list = []
    tools += [dms_toolset(), labor_toolset(), submit_claim_tool, AgentTool(agent=coverage_explainer)]
    tools.append(parts_lookup_tool())
    tools += [preload_memory, load_artifacts]
    if (claims_api := claims_api_toolset()) is not None:
        tools = [t for t in tools if t is not submit_claim_tool] + [claims_api]
    tools.append(AgentTool(agent=labor_estimator))
    return tools


root_agent = Agent(
    name="warranty_desk",
    model=MODEL,
    instruction="\n".join(INSTRUCTION_PARTS),
    tools=build_tools(),
    sub_agents=[claim_intake],
    before_agent_callback=seed_state,
    after_agent_callback=remember_claims,
    before_tool_callback=validate_vin,
)

app = App(
    name="warranty_claim",
    root_agent=root_agent,
    events_compaction_config=EventsCompactionConfig(compaction_interval=5, overlap_size=1),
    plugins=default_plugins(),
)
