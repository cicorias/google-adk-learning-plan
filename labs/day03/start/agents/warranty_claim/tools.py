"""Tools for the warranty desk: DMS over MCP, labor times over OpenAPI, claim submission."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from google.adk.agents import Context
from google.adk.tools import FunctionTool
from google.adk.tools.mcp_tool import McpToolset, StdioConnectionParams, StreamableHTTPConnectionParams
from google.adk.tools.openapi_tool import OpenAPIToolset
from mcp import StdioServerParameters

from . import config

TREE_ROOT = Path(__file__).resolve().parents[2]   # the folder that holds agents/, dms_mcp/, platform_kit/ ...
DMS_TOOLS = ["get_vehicle", "get_service_history", "check_coverage"]


def dms_toolset() -> McpToolset:
    """The mock DMS over MCP: stdio for local labs, Streamable HTTP when DMS_MCP_URL is set."""
    # TODO(lab 3): Connect to the DMS MCP server (stdio by default, Streamable HTTP when config.DMS_MCP_URL is set).
    raise NotImplementedError("return an McpToolset for the DMS server")


def _dms_headers():
    return None


def labor_toolset() -> OpenAPIToolset:
    """Labor-time lookups generated from an OpenAPI spec (see labor_api/openapi.yaml)."""
    # TODO(lab 3): Build an OpenAPIToolset from labor_api/openapi.yaml. Local URLs need allow_private_network_access.
    raise NotImplementedError("return an OpenAPIToolset for the labor API")


async def submit_claim(vin: str, component: str, amount_usd: float, labor_opcode: str, ctx: Context) -> dict:
    """Submit a warranty claim to the OEM for a covered repair.

    Args:
      vin: 17-character VIN.
      component: Failed component (as used in check_coverage).
      amount_usd: Total claim amount (parts + labor) in US dollars.
      labor_opcode: Labor operation code from the labor-times lookup.
    """
    # TODO(lab 3): Number claims from session state ("claim_seq") and build claim_id like WC-0001.
    claim_id = "WC-0000"
    return {"claim_id": claim_id, "status": "SUBMITTED", "amount_usd": amount_usd}


def needs_confirmation(amount_usd: float, **_: object) -> bool:
    """Ask the dealer to confirm large claims before they are sent."""
    # TODO(lab 3): Require confirmation when the amount is above config.CONFIRM_ABOVE_USD.
    return False


submit_claim_tool = FunctionTool(submit_claim, require_confirmation=needs_confirmation)




