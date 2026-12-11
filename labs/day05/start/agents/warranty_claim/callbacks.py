"""Use-case (tenant) callbacks. Mandatory platform policy lives in platform_kit plugins instead."""
from __future__ import annotations

import os
import re
from typing import Any

from google.adk.agents import Context


def seed_state(callback_context: Context) -> None:
    """before_agent_callback: make sure user- and app-scoped defaults exist."""
    # TODO(lab 5): Seed user:dealer_id (per dealer user) and app:labor_rate_usd (shared across the app) if missing.
    return None


async def remember_claims(callback_context: Context) -> None:
    """after_agent_callback: once a claim is submitted, copy the session into long-term memory."""
    # TODO(lab 5): When last_claim_id changes, call add_session_to_memory() once for that claim.
    return None


