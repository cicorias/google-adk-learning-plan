"""Warranty desk: the conversational entry point dealers use to file warranty claims.

`build_app(settings)` builds a fresh agent tree every time it is called. ADK's loaders (`adk web`, `adk run`,
`adk api_server`, `adk eval`, Agent Runtime) look for the module-level names `app` and `root_agent`, so this
module exports exactly those two, built once with settings from the environment. Everything else is built
inside the factory: tests call `build_app()` for an isolated tree instead of changing a shared one.
"""
from __future__ import annotations

from google.adk import Agent
from google.adk.apps import App
from google.adk.apps.app import EventsCompactionConfig
from google.adk.code_executors import BuiltInCodeExecutor
from google.adk.models import BaseLlm
from google.adk.tools import AgentTool, load_artifacts, preload_memory

from platform_kit.models import resolve_model
from platform_kit.plugins import default_plugins

from .callbacks import remember_claims, seed_state, validate_vin
from .config import Settings
from .remote import parts_lookup_tool
from .schemas import ClaimDraft
from .tools import claims_api_toolset, dms_toolset, labor_toolset, submit_claim_tool

Model = str | BaseLlm

INSTRUCTION_PARTS = [
    "You help dealership service advisors file warranty claims for vehicles.",
    "Use claim_intake to turn the advisor's message into a structured draft. Current draft: {claim_draft?}",
    "Always finish your turn with a reply to the advisor in plain sentences, never raw JSON. If the draft is missing "
    "a detail you need, such as mileage, ask for it.",
    "Before discussing coverage, look the vehicle up in the DMS (get_vehicle, get_service_history).",
    "Always call check_coverage before submit_claim, and never submit a claim that is not covered.",
    "Find the labor operation and hours with the labor-times tools; use coverage_explainer for plan questions.",
    "Use parts_lookup to map diagnostic codes to the failed part, its price and availability.",
    "Call parts_lookup once per diagnostic code or part. If it finds nothing, tell the advisor the part isn't in "
    "the catalog and ask for the part number; don't search again with other words.",
    "The dealer is {user:dealer_id?} and the labor rate is {app:labor_rate_usd?} USD/hour. "
    "Past claims for this dealer may appear in memory; mention relevant ones.",
    "Use labor_estimator to compute the claim total before submitting.",
    "Confirm the VIN, component, amount and labor operation with the advisor before submitting.",
    "If submit_claim returns an error or is blocked, say plainly that the claim was NOT submitted and why. Never "
    "say it was submitted, queued, escalated or sent for review: no tool does that.",
]


def coverage_explainer_agent(model: Model) -> Agent:
    return Agent(
        name="coverage_explainer",
        model=model,
        description="Explains warranty coverage terms (powertrain, basic, emissions) in plain language.",
        instruction=("Explain warranty coverage plainly and briefly. Never promise that a claim will be approved; "
                     "approval depends on the coverage check and OEM review."),
    )


def claim_intake_agent(model: Model) -> Agent:
    return Agent(
        name="claim_intake",
        model=model,
        mode="single_turn",
        description="Extracts VIN, mileage, component, symptom and DTC codes from a dealer's message.",
        instruction="Extract the claim fields from the message. Use null for anything that is not stated.",
        output_schema=ClaimDraft,
        output_key="claim_draft",
    )


def labor_estimator_agent(model: Model) -> Agent:
    return Agent(
        name="labor_estimator",
        model=model,
        description="Computes claim totals: labor hours x labor rate + parts, rounded to cents.",
        instruction=("Compute the claim total with code. Inputs: labor hours, hourly labor rate, list of part "
                     "prices. Return a short breakdown and the total in USD."),
        code_executor=BuiltInCodeExecutor(),
    )


def build_app(settings: Settings | None = None) -> App:
    """Build a fresh warranty desk App. `settings` defaults to Settings() (read from the environment)."""
    settings = settings or Settings()
    # TODO(lab 10): Resolve models through platform model classes ("fast", "reasoning"), with settings.model as default.
    model: Model = settings.model
    reasoning_model: Model = settings.model

    coverage_explainer = coverage_explainer_agent(reasoning_model)
    tools: list = []
    tools += [dms_toolset(settings), labor_toolset(settings), submit_claim_tool(settings),
              AgentTool(agent=coverage_explainer)]
    tools.append(parts_lookup_tool(settings))
    tools += [preload_memory, load_artifacts]
    if (claims_api := claims_api_toolset(settings)) is not None:
        tools = [t for t in tools if getattr(t, "name", None) != "submit_claim"] + [claims_api]
    tools.append(AgentTool(agent=labor_estimator_agent(model)))

    root_agent = Agent(
        name="warranty_desk",
        model=model,
        instruction="\n".join(INSTRUCTION_PARTS),
        tools=tools,
        sub_agents=[claim_intake_agent(model)],
        before_agent_callback=seed_state,
        after_agent_callback=remember_claims,
        before_tool_callback=validate_vin,
    )

    return App(
        name="warranty_claim",
        root_agent=root_agent,
        events_compaction_config=EventsCompactionConfig(compaction_interval=5, overlap_size=1),
        plugins=default_plugins(),
    )


# The ADK loader contract: module-level `app` (preferred) and `root_agent` (adk eval looks for this one).
app = build_app()
root_agent = app.root_agent
