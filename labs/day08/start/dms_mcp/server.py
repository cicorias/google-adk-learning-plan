"""Mock DMS exposed as an MCP server.

    python dms_mcp/server.py                     # stdio (spawned by McpToolset)
    python dms_mcp/server.py streamable-http     # http://127.0.0.1:8100/mcp (shared service)
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # allow `python dms_mcp/server.py`

from mcp.server.mcpserver import Context, MCPServer  # mcp>=2 (on 1.x: from mcp.server.fastmcp import FastMCP)

from dms_mcp import data

mcp = MCPServer("dms", instructions="Fictitious dealer management system: vehicles, repair orders, coverage.")

# TODO(lab 8): Join the caller's trace: ADK puts W3C trace context in the MCP request `_meta`, not HTTP headers.
from contextlib import nullcontext as _nullcontext


def _traced(ctx, name):  # TODO: extract the trace context from ctx.request_context.meta and open a span
    return _nullcontext()


@mcp.tool()
def get_vehicle(vin: str, ctx: Context | None = None) -> dict:
    """Look up a vehicle in the dealer management system by its 17-character VIN."""
    with _traced(ctx, "get_vehicle"):
        return data.get_vehicle(vin)


@mcp.tool()
def get_service_history(vin: str, ctx: Context | None = None) -> list[dict]:
    """Return the repair orders (RO number, date, complaint, DTC codes, technician note) for a VIN."""
    with _traced(ctx, "get_service_history"):
        return data.get_service_history(vin)


@mcp.tool()
def check_coverage(vin: str, component: str, mileage: int, ctx: Context | None = None) -> dict:
    """Check whether a component is covered by the vehicle's warranty at the given mileage."""
    with _traced(ctx, "check_coverage"):
        return data.check_coverage(vin, component, mileage)


def main() -> None:
    transport = sys.argv[1] if len(sys.argv) > 1 else "stdio"
    if transport == "stdio":
        mcp.run(transport="stdio")
    else:
        # TODO(lab 8): Initialise telemetry for the shared HTTP service.
        mcp.run(transport="streamable-http", host=os.getenv("HOST", "127.0.0.1"),
                port=int(os.getenv("PORT", "8100")), stateless_http=True)


if __name__ == "__main__":
    main()
