"""Shared OEM parts-lookup agent, exposed over A2A.  uvicorn parts_agent.agent:a2a_app --port 8200

A platform-owned service: many use cases call it, so it has its own card, lifecycle and SLOs.
"""
from __future__ import annotations

import os

from google.adk import Agent
from google.adk.a2a.utils.agent_to_a2a import to_a2a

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


root_agent = Agent(
    name="parts_lookup",
    model=os.getenv("PARTS_MODEL", os.getenv("WARRANTY_MODEL", "gemini-3.5-flash")),
    description="Shared OEM parts catalog: maps diagnostic codes to parts, prices and availability.",
    instruction="Answer only from tool results. Give part number, description, price and availability.",
    tools=[find_parts, part_availability],
)

PORT = int(os.getenv("PORT", "8200"))
# TODO(lab 4): Expose root_agent over A2A with to_a2a(). The port only goes into the card, so it must match uvicorn's.
a2a_app = None

