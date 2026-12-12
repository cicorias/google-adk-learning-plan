# @file 5
"""Use-case (tenant) callbacks. Mandatory platform policy lives in platform_kit plugins instead."""
from __future__ import annotations

import os
# @lab 6 keep
import re
from typing import Any
# @end

from google.adk.agents import Context


def seed_state(callback_context: Context) -> None:
    """before_agent_callback: make sure user- and app-scoped defaults exist."""
    # @lab 5 Seed user:dealer_id (per dealer user) and app:labor_rate_usd (shared across the app) if missing.
    state = callback_context.state
    if "user:dealer_id" not in state:
        state["user:dealer_id"] = os.getenv("DEALER_ID", "D-1001")
    if "app:labor_rate_usd" not in state:
        state["app:labor_rate_usd"] = float(os.getenv("LABOR_RATE_USD", "165"))
    # @end
    return None


async def remember_claims(callback_context: Context) -> None:
    """after_agent_callback: once a claim is submitted, copy the session into long-term memory."""
    # @lab 5 When last_claim_id changes, call add_session_to_memory() once for that claim.
    state = callback_context.state
    claim_id = state.get("last_claim_id")
    if claim_id and state.get("memory_saved_for") != claim_id:
        await callback_context.add_session_to_memory()
        state["memory_saved_for"] = claim_id
    # @end
    return None


# @lab 6 Tenant guardrail: refuse DMS calls with a malformed VIN before they reach the tool.
VIN_RE = re.compile(r"^[A-HJ-NPR-Z0-9]{17}$")


def validate_vin(tool: Any, args: dict[str, Any], tool_context: Context) -> dict | None:
    vin = args.get("vin")
    if vin is not None and not VIN_RE.match(str(vin).strip().upper()):
        return {"error": f"'{vin}' is not a valid 17-character VIN (letters I, O and Q are never used)."}
    return None
# @stub
#| def validate_vin(tool: Any, args: dict[str, Any], tool_context: Context) -> dict | None:
#|     return None  # TODO: return {"error": ...} for a VIN that isn't 17 valid characters
# @end
