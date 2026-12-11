"""Tools for the warranty desk: DMS over MCP, labor times over OpenAPI, claim submission."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from google.adk.agents import Context
from google.adk.tools import FunctionTool
from google.adk.tools.mcp_tool import McpToolset, StdioConnectionParams, StreamableHTTPConnectionParams
from google.adk.tools.openapi_tool import OpenAPIToolset
from google.genai import types
from mcp import StdioServerParameters

from . import config

TREE_ROOT = Path(__file__).resolve().parents[2]   # the folder that holds agents/, dms_mcp/, platform_kit/ ...
DMS_TOOLS = ["get_vehicle", "get_service_history", "check_coverage"]


def dms_toolset() -> McpToolset:
    """The mock DMS over MCP: stdio for local labs, Streamable HTTP when DMS_MCP_URL is set."""
    if config.DMS_MCP_URL:
        return McpToolset(connection_params=StreamableHTTPConnectionParams(url=config.DMS_MCP_URL),
                          tool_filter=DMS_TOOLS, header_provider=_dms_headers())
    server = StdioServerParameters(command=sys.executable, args=[str(TREE_ROOT / "dms_mcp" / "server.py")],
                                   cwd=str(TREE_ROOT))
    return McpToolset(connection_params=StdioConnectionParams(server_params=server, timeout=20),
                      tool_filter=DMS_TOOLS)


def _dms_headers():
    from platform_kit.auth import id_token_header_provider
    return id_token_header_provider(config.DMS_MCP_URL)


def labor_toolset() -> OpenAPIToolset:
    """Labor-time lookups generated from an OpenAPI spec (see labor_api/openapi.yaml)."""
    spec = (TREE_ROOT / "labor_api" / "openapi.yaml").read_text(encoding="utf-8")
    spec = spec.replace("http://127.0.0.1:8300", config.LABOR_API_URL)
    return OpenAPIToolset(spec_str=spec, spec_str_type="yaml",
                          allow_private_network_access=config.LABOR_API_URL.startswith(("http://127.", "http://localhost")))


async def submit_claim(vin: str, component: str, amount_usd: float, labor_opcode: str, ctx: Context) -> dict:
    """Submit a warranty claim to the OEM for a covered repair.

    Args:
      vin: 17-character VIN.
      component: Failed component (as used in check_coverage).
      amount_usd: Total claim amount (parts + labor) in US dollars.
      labor_opcode: Labor operation code from the labor-times lookup.
    """
    seq = int(ctx.state.get("user:claim_count", 0)) + 1
    ctx.state["user:claim_count"] = seq
    claim_id = f"WC-{ctx.state.get('user:dealer_id', 'D-0000')}-{seq:04d}"
    ctx.state["last_claim_id"] = claim_id
    record = {"claim_id": claim_id, "vin": vin, "component": component, "amount_usd": amount_usd,
              "labor_opcode": labor_opcode, "status": "SUBMITTED"}
    await ctx.save_artifact(f"claim-{claim_id}.json",
                                      types.Part.from_bytes(data=json.dumps(record).encode(),
                                                            mime_type="application/json"))
    return {"claim_id": claim_id, "status": "SUBMITTED", "amount_usd": amount_usd}


def needs_confirmation(amount_usd: float, **_: object) -> bool:
    """Ask the dealer to confirm large claims before they are sent."""
    return float(amount_usd) > config.CONFIRM_ABOVE_USD


submit_claim_tool = FunctionTool(submit_claim, require_confirmation=needs_confirmation)


def claims_api_toolset() -> OpenAPIToolset | None:
    from platform_kit.auth import oauth2_from_env
    scheme_and_cred = oauth2_from_env("OEM_CLAIMS")
    if scheme_and_cred is None:
        return None
    scheme, credential = scheme_and_cred
    spec = (TREE_ROOT / "oem_claims" / "openapi.yaml").read_text(encoding="utf-8")
    url = __import__("os").getenv("OEM_CLAIMS_URL", "http://127.0.0.1:8400")
    return OpenAPIToolset(spec_str=spec.replace("http://127.0.0.1:8400", url), spec_str_type="yaml",
                          auth_scheme=scheme, auth_credential=credential,
                          allow_private_network_access=url.startswith(("http://127.", "http://localhost")))


def dms_from_config(args=None) -> McpToolset:
    return dms_toolset()


def labor_from_config(args=None) -> OpenAPIToolset:
    return labor_toolset()
