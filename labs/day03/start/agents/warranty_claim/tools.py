"""Tools for the warranty desk: DMS over MCP, labor times over OpenAPI, claim submission."""
from __future__ import annotations

import sys
from functools import partial
from pathlib import Path

from google.adk.agents import Context
from google.adk.tools import FunctionTool
from google.adk.tools.mcp_tool import McpToolset, StdioConnectionParams, StreamableHTTPConnectionParams
from google.adk.tools.openapi_tool import OpenAPIToolset
from mcp import StdioServerParameters

from .config import Settings

TREE_ROOT = Path(__file__).resolve().parents[2]   # the folder that holds agents/, dms_mcp/, platform_kit/ ...
DMS_TOOLS = ["get_vehicle", "get_service_history", "check_coverage"]


def dms_toolset(settings: Settings) -> McpToolset:
    """The mock DMS over MCP: stdio for local labs, Streamable HTTP when settings.dms_mcp_url is set."""
    # TODO(lab 3): Connect to the DMS MCP server (stdio by default, Streamable HTTP when settings.dms_mcp_url is set).
    raise NotImplementedError("return an McpToolset for the DMS server")


def _dms_headers(url: str):
    return None


def labor_toolset(settings: Settings) -> OpenAPIToolset:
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


def needs_confirmation(amount_usd: float, *, threshold: float, **_: object) -> bool:
    """Ask the dealer to confirm large claims before they are sent.

    ADK calls this with the tool's arguments as keywords; `threshold` is bound in submit_claim_tool.
    """
    # TODO(lab 3): Require confirmation when the amount is above the threshold.
    return False


def submit_claim_tool(settings: Settings) -> FunctionTool:
    """submit_claim, asking for confirmation above settings.confirm_above_usd."""
    return FunctionTool(submit_claim,
                        require_confirmation=partial(needs_confirmation, threshold=settings.confirm_above_usd))




