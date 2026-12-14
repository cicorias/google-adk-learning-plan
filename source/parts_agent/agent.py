# @file 4
"""Shared OEM parts-lookup agent, exposed over A2A.  uvicorn parts_agent.agent:a2a_app --port 8200

A platform-owned service: many use cases call it, so it has its own card, lifecycle and SLOs.
"""
from __future__ import annotations

import os

from google.adk import Agent
from google.adk.a2a.utils.agent_to_a2a import to_a2a
# @lab 8 keep
from opentelemetry.instrumentation.asgi import OpenTelemetryMiddleware

from platform_kit.telemetry import init_telemetry
# @end
# @lab 6 keep
from platform_kit.resilience import ensure_request_policy, handle_model_error
# @end

PARTS = {
    "P0730": [{"part_no": "TCM-4471", "desc": "Transmission control module", "price_usd": 812.00}],
    "P0420": [{"part_no": "CAT-2210", "desc": "Catalytic converter assembly", "price_usd": 1395.50}],
}
STOCK = {"TCM-4471": {"on_hand": 0, "dc_eta_days": 2}, "CAT-2210": {"on_hand": 3, "dc_eta_days": 0}}


def find_parts(dtc_code: str, model: str = "") -> list[dict]:
    """Find candidate replacement parts for a diagnostic trouble code (DTC) such as P0730."""
    return PARTS.get(dtc_code.strip().upper(), [])


def part_availability(part_no: str, dealer_id: str = "") -> dict:
    """Check stock for a part at the dealer and the regional distribution center."""
    return {"part_no": part_no, **STOCK.get(part_no.strip().upper(), {"on_hand": 0, "dc_eta_days": None})}


def tool_budget(tool, args, tool_context) -> dict | None:
    """Stop runaway searches in code. Asked for a part with no DTC code, the model once guessed codes for 12
    minutes (450 find_parts calls in one request). After PARTS_MAX_TOOL_CALLS calls (default 6) per request, tools
    return an error telling the model to answer with what it has."""
    limit = int(os.getenv("PARTS_MAX_TOOL_CALLS", "6"))
    used = tool_context.state.get("temp:tool_calls", 0) + 1
    tool_context.state["temp:tool_calls"] = used
    if used > limit:
        return {"error": f"Tool call limit ({limit}) reached for this request. Stop searching and answer "
                         "with what you found; if nothing, say the part isn't in the catalog."}
    return None


root_agent = Agent(
    name="parts_lookup",
    model=os.getenv("PARTS_MODEL", os.getenv("WARRANTY_MODEL", "gemini-3.5-flash")),
    description="Shared OEM parts catalog: maps diagnostic codes to parts, prices and availability.",
    instruction=("Answer only from tool results. Give part number, description, price and availability. "
                 "find_parts takes a diagnostic trouble code (DTC) such as P0730. If the request has no DTC code, "
                 "or find_parts finds nothing, say the part isn't in the catalog and ask for the DTC code or part "
                 "number. Never guess codes."),
    tools=[find_parts, part_availability],
    before_tool_callback=tool_budget,
    # @lab 6 keep
    # Served without the platform plugins, so attach the model retry policy and error handling directly.
    before_model_callback=ensure_request_policy,
    on_model_error_callback=handle_model_error,
    # @end
)

PORT = int(os.getenv("PORT", "8200"))
# @lab 4 Expose root_agent over A2A with to_a2a(). The port only goes into the card, so it must match uvicorn's.
# On Cloud Run set PUBLIC_HOST=<service host>, PUBLIC_PORT=443, PUBLIC_PROTOCOL=https.
a2a_app = to_a2a(root_agent, host=os.getenv("PUBLIC_HOST", "127.0.0.1"),
                 port=int(os.getenv("PUBLIC_PORT", str(PORT))), protocol=os.getenv("PUBLIC_PROTOCOL", "http"))
# @stub
#| a2a_app = None
# @end

# @lab 8 Join incoming traces: to_a2a returns plain Starlette, so add OpenTelemetry ASGI middleware.
init_telemetry("parts-agent")
a2a_app = OpenTelemetryMiddleware(a2a_app)
# @end
