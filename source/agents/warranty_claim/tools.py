# @file 3
"""Tools for the warranty desk: DMS over MCP, labor times over OpenAPI, claim submission."""
from __future__ import annotations

# @lab 5 keep
import json
# @end
import sys
from functools import partial
from pathlib import Path

from google.adk.agents import Context
from google.adk.tools import FunctionTool
from google.adk.tools.mcp_tool import McpToolset, StdioConnectionParams, StreamableHTTPConnectionParams
from google.adk.tools.openapi_tool import OpenAPIToolset
# @lab 5 keep
from google.genai import types
# @end
from mcp import StdioServerParameters

from .config import Settings

TREE_ROOT = Path(__file__).resolve().parents[2]   # the folder that holds agents/, dms_mcp/, platform_kit/ ...
DMS_TOOLS = ["get_vehicle", "get_service_history", "check_coverage"]


def dms_toolset(settings: Settings) -> McpToolset:
    """The mock DMS over MCP: stdio for local labs, Streamable HTTP when settings.dms_mcp_url is set."""
    # @lab 3 Connect to the DMS MCP server (stdio by default, Streamable HTTP when settings.dms_mcp_url is set).
    if settings.dms_mcp_url:
        return McpToolset(connection_params=StreamableHTTPConnectionParams(url=settings.dms_mcp_url),
                          tool_filter=DMS_TOOLS, header_provider=_dms_headers(settings.dms_mcp_url))
    # `python -m` from the tree root: the child gets a minimal environment (no PYTHONPATH), and -m puts the
    # working directory on sys.path so `dms_mcp` imports.
    server = StdioServerParameters(command=sys.executable, args=["-m", "dms_mcp.server"], cwd=str(TREE_ROOT))
    return McpToolset(connection_params=StdioConnectionParams(server_params=server, timeout=20),
                      tool_filter=DMS_TOOLS)
    # @stub
    #| raise NotImplementedError("return an McpToolset for the DMS server")
    # @end


# @lab 3-6 keep
def _dms_headers(url: str):
    return None
# @end
# @lab 7 Service-to-service identity: send a Google ID token for the DMS audience when calling it over HTTP.
def _dms_headers(url: str):
    from platform_kit.auth import id_token_header_provider
    return id_token_header_provider(url)
# @stub
#| def _dms_headers(url: str):
#|     return None
# @end


def labor_toolset(settings: Settings) -> OpenAPIToolset:
    """Labor-time lookups generated from an OpenAPI spec (see labor_api/openapi.yaml)."""
    # @lab 3 Build an OpenAPIToolset from labor_api/openapi.yaml. Local URLs need allow_private_network_access.
    spec = (TREE_ROOT / "labor_api" / "openapi.yaml").read_text(encoding="utf-8")
    url = settings.labor_api_url
    return OpenAPIToolset(spec_str=spec.replace("http://127.0.0.1:8300", url), spec_str_type="yaml",
                          allow_private_network_access=url.startswith(("http://127.", "http://localhost")))
    # @stub
    #| raise NotImplementedError("return an OpenAPIToolset for the labor API")
    # @end


async def submit_claim(vin: str, component: str, amount_usd: float, labor_opcode: str, ctx: Context) -> dict:
    """Submit a warranty claim to the OEM for a covered repair.

    Args:
      vin: 17-character VIN.
      component: Failed component (as used in check_coverage).
      amount_usd: Total claim amount (parts + labor) in US dollars.
      labor_opcode: Labor operation code from the labor-times lookup.
    """
    # @lab 3-4 Number claims from session state ("claim_seq") and build claim_id like WC-0001.
    seq = int(ctx.state.get("claim_seq", 0)) + 1
    ctx.state["claim_seq"] = seq
    claim_id = f"WC-{seq:04d}"
    # @stub
    #| claim_id = "WC-0000"
    # @end
    # @lab 5 Number claims per dealer user (user: state), remember the last claim, and save a JSON artifact.
    seq = int(ctx.state.get("user:claim_count", 0)) + 1
    ctx.state["user:claim_count"] = seq
    claim_id = f"WC-{ctx.state.get('user:dealer_id', 'D-0000')}-{seq:04d}"
    ctx.state["last_claim_id"] = claim_id
    record = {"claim_id": claim_id, "vin": vin, "component": component, "amount_usd": amount_usd,
              "labor_opcode": labor_opcode, "status": "SUBMITTED"}
    await ctx.save_artifact(f"claim-{claim_id}.json",
                                      types.Part.from_bytes(data=json.dumps(record).encode(),
                                                            mime_type="application/json"))
    # @stub
    #| seq = int(ctx.state.get("claim_seq", 0)) + 1
    #| ctx.state["claim_seq"] = seq
    #| claim_id = f"WC-{seq:04d}"
    # @end
    return {"claim_id": claim_id, "status": "SUBMITTED", "amount_usd": amount_usd}


def needs_confirmation(amount_usd: float, *, threshold: float, **_: object) -> bool:
    """Ask the dealer to confirm large claims before they are sent.

    ADK calls this with the tool's arguments as keywords; `threshold` is bound in submit_claim_tool.
    """
    # @lab 3 Require confirmation when the amount is above the threshold.
    return float(amount_usd) > threshold
    # @stub
    #| return False
    # @end


def submit_claim_tool(settings: Settings) -> FunctionTool:
    """submit_claim, asking for confirmation above settings.confirm_above_usd."""
    return FunctionTool(submit_claim,
                        require_confirmation=partial(needs_confirmation, threshold=settings.confirm_above_usd))


# @lab 7 When an OEM OAuth client is configured, submit through the OEM claims API as the dealer (3-legged OAuth).
def claims_api_toolset(settings: Settings) -> OpenAPIToolset | None:
    from platform_kit.auth import oauth2_from_env
    scheme_and_cred = oauth2_from_env("OEM_CLAIMS")
    if scheme_and_cred is None:
        return None
    scheme, credential = scheme_and_cred
    spec = (TREE_ROOT / "oem_claims" / "openapi.yaml").read_text(encoding="utf-8")
    url = settings.oem_claims_url
    return OpenAPIToolset(spec_str=spec.replace("http://127.0.0.1:8400", url), spec_str_type="yaml",
                          auth_scheme=scheme, auth_credential=credential,
                          allow_private_network_access=url.startswith(("http://127.", "http://localhost")))
# @stub
#| def claims_api_toolset(settings: Settings) -> OpenAPIToolset | None:
#|     return None  # TODO: use platform_kit.auth.oauth2_from_env("OEM_CLAIMS") and oem_claims/openapi.yaml
# @end


# @lab 10 Factories for YAML agents: `tools: [{name: warranty_claim.tools.dms_from_config, args: {...}}]`.
# YAML can't pass a Settings object, so each factory builds one from the environment when ADK calls it.
def dms_from_config(args=None) -> McpToolset:
    return dms_toolset(Settings())


def labor_from_config(args=None) -> OpenAPIToolset:
    return labor_toolset(Settings())


def submit_claim_from_config(args=None) -> FunctionTool:
    return submit_claim_tool(Settings())
# @end
