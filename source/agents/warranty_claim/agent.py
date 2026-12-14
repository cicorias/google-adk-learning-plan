# @file 1
"""Warranty desk: the conversational entry point dealers use to file warranty claims.

`build_app(settings)` builds a fresh agent tree every time it is called. ADK's loaders (`adk web`, `adk run`,
`adk api_server`, `adk eval`, Agent Runtime) look for the module-level names `app` and `root_agent`, so this
module exports exactly those two, built once with settings from the environment. Everything else is built
inside the factory: tests call `build_app()` for an isolated tree instead of changing a shared one.
"""
from __future__ import annotations

from google.adk import Agent
from google.adk.apps import App
# @lab 5 keep
from google.adk.apps.app import EventsCompactionConfig
# @end
# @lab 9 keep
from google.adk.code_executors import BuiltInCodeExecutor
# @end
from google.adk.models import BaseLlm
# @lab 3 keep
from google.adk.tools import AgentTool
# @end
# @lab 5 keep
from google.adk.tools import load_artifacts, preload_memory
# @end

# @lab 6 keep
from platform_kit.plugins import default_plugins
# @end
# @lab 10 keep
from platform_kit.models import resolve_model
# @end

# @lab 5 keep
from .callbacks import remember_claims, seed_state
# @end
# @lab 6 keep
from .callbacks import validate_vin
# @end
from .config import Settings
# @lab 4 keep
from .remote import parts_lookup_tool
# @end
from .schemas import ClaimDraft
# @lab 3 keep
from .tools import dms_toolset, labor_toolset, submit_claim_tool
# @end
# @lab 7 keep
from .tools import claims_api_toolset
# @end

Model = str | BaseLlm

INSTRUCTION_PARTS = [
    "You help dealership service advisors file warranty claims for vehicles.",
    "Use claim_intake to turn the advisor's message into a structured draft. Current draft: {claim_draft?}",
    "Always finish your turn with a reply to the advisor in plain sentences, never raw JSON. If the draft is missing "
    "a detail you need, such as mileage, ask for it.",
    # @lab 1-2 keep
    "Transfer to coverage_explainer when the advisor asks what a warranty plan covers.",
    # @end
    # @lab 3 Tell the model how to use the DMS, labor-time and submit tools.
    "Before discussing coverage, look the vehicle up in the DMS (get_vehicle, get_service_history).",
    "Always call check_coverage before submit_claim, and never submit a claim that is not covered.",
    "Find the labor operation and hours with the labor-times tools; use coverage_explainer for plan questions.",
    # @end
    # @lab 4 Tell the model to use the shared parts agent.
    "Use parts_lookup to map diagnostic codes to the failed part, its price and availability.",
    # @end
    # @lab 4 keep
    "Call parts_lookup once per diagnostic code or part. If it finds nothing, tell the advisor the part isn't in "
    "the catalog and ask for the part number; don't search again with other words.",
    # @end
    # @lab 5 Mention dealer context and memory.
    "The dealer is {user:dealer_id?} and the labor rate is {app:labor_rate_usd?} USD/hour. "
    "Past claims for this dealer may appear in memory; mention relevant ones.",
    # @end
    # @lab 9 Tell the model to compute totals with labor_estimator.
    "Use labor_estimator to compute the claim total before submitting.",
    # @end
    "Confirm the VIN, component, amount and labor operation with the advisor before submitting.",
    # @lab 6 keep
    "If submit_claim returns an error or is blocked, say plainly that the claim was NOT submitted and why. Never "
    "say it was submitted, queued, escalated or sent for review: no tool does that.",
    # @end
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
    # @lab 1 Return a single_turn agent that extracts a ClaimDraft (output_schema) into state["claim_draft"].
    return Agent(
        name="claim_intake",
        model=model,
        mode="single_turn",
        description="Extracts VIN, mileage, component, symptom and DTC codes from a dealer's message.",
        instruction="Extract the claim fields from the message. Use null for anything that is not stated.",
        output_schema=ClaimDraft,
        output_key="claim_draft",
    )
    # @stub
    #| return Agent(name="claim_intake", model=model, instruction="Not implemented yet.")
    # @end


# @lab 9 Add a labor estimator that computes totals with a code executor (Gemini's built-in sandbox).
def labor_estimator_agent(model: Model) -> Agent:
    return Agent(
        name="labor_estimator",
        model=model,
        description="Computes claim totals: labor hours x labor rate + parts, rounded to cents.",
        instruction=("Compute the claim total with code. Inputs: labor hours, hourly labor rate, list of part "
                     "prices. Return a short breakdown and the total in USD."),
        code_executor=BuiltInCodeExecutor(),
    )
# @end


def build_app(settings: Settings | None = None) -> App:
    """Build a fresh warranty desk App. `settings` defaults to Settings() (read from the environment)."""
    settings = settings or Settings()
    # @lab 1-9 keep
    model: Model = settings.model
    reasoning_model: Model = settings.model
    # @end
    # @lab 10 Resolve models through platform model classes ("fast", "reasoning"), with settings.model as default.
    model = resolve_model("fast", default=settings.model)
    reasoning_model = resolve_model("reasoning", default=settings.model)
    # @stub
    #| model: Model = settings.model
    #| reasoning_model: Model = settings.model
    # @end

    coverage_explainer = coverage_explainer_agent(reasoning_model)
    tools: list = []
    # @lab 3 Add the DMS MCP toolset, the labor OpenAPI toolset, submit_claim_tool and AgentTool(coverage_explainer).
    tools += [dms_toolset(settings), labor_toolset(settings), submit_claim_tool(settings),
              AgentTool(agent=coverage_explainer)]
    # @end
    # @lab 4 Add the remote parts-lookup agent (A2A) as a tool.
    tools.append(parts_lookup_tool(settings))
    # @end
    # @lab 5 Add preload_memory (recall past claims) and load_artifacts (read saved claim files).
    tools += [preload_memory, load_artifacts]
    # @end
    # @lab 7 If an OEM OAuth client is configured, submit through the OEM claims API instead of the local tool.
    if (claims_api := claims_api_toolset(settings)) is not None:
        tools = [t for t in tools if getattr(t, "name", None) != "submit_claim"] + [claims_api]
    # @end
    # @lab 9 Add labor_estimator as an AgentTool.
    tools.append(AgentTool(agent=labor_estimator_agent(model)))
    # @end

    root_agent = Agent(
        name="warranty_desk",
        model=model,
        instruction="\n".join(INSTRUCTION_PARTS),
        tools=tools,
        # @lab 1-2 keep
        sub_agents=[claim_intake_agent(model), coverage_explainer],
        # @end
        # @lab 3 claim_intake stays a sub-agent; coverage_explainer moved to tools (AgentTool).
        sub_agents=[claim_intake_agent(model)],
        # @stub
        #| sub_agents=[claim_intake_agent(model), coverage_explainer],
        # @end
        # @lab 5 Register the state-seeding and memory callbacks.
        before_agent_callback=seed_state,
        after_agent_callback=remember_claims,
        # @end
        # @lab 6 Register the tenant VIN guardrail as a before_tool_callback.
        before_tool_callback=validate_vin,
        # @end
    )

    return App(
        name="warranty_claim",
        root_agent=root_agent,
        # @lab 5 Compact long conversations: summarize every 5 invocations, keep 1 overlapping.
        events_compaction_config=EventsCompactionConfig(compaction_interval=5, overlap_size=1),
        # @end
        # @lab 6 Attach the platform's default plugins (audit, policy, PII redaction, retry, global instruction).
        plugins=default_plugins(),
        # @end
    )


# The ADK loader contract: module-level `app` (preferred) and `root_agent` (adk eval looks for this one).
app = build_app()
root_agent = app.root_agent
