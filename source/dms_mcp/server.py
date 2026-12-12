# @file 3
"""Mock DMS exposed as an MCP server.

    python -m dms_mcp.server                     # stdio (spawned by McpToolset), from the tree root
    python -m dms_mcp.server streamable-http     # http://127.0.0.1:8100/mcp (shared service)
"""
from __future__ import annotations

import os
import sys
# @lab 3-7 keep
from contextlib import nullcontext
# @end
# @lab 8 keep
from contextlib import contextmanager
# @end

from mcp.server.mcpserver import Context, MCPServer  # mcp>=2 (on 1.x: from mcp.server.fastmcp import FastMCP)
# @lab 8 keep
from opentelemetry import propagate, trace
# @end

from dms_mcp import data

mcp = MCPServer("dms", instructions="Fictitious dealer management system: vehicles, repair orders, coverage.")

# @lab 3-7 keep
def _traced(ctx: Context | None, name: str):
    """No tracing yet: lesson 8 joins the caller's trace here."""
    return nullcontext()
# @end
# @lab 8 Join the caller's trace: ADK puts W3C trace context in the MCP request `_meta`, not HTTP headers.
_tracer = trace.get_tracer("dms_mcp")


@contextmanager
def _traced(ctx: Context | None, name: str):
    carrier: dict = {}
    meta = getattr(getattr(ctx, "request_context", None), "meta", None) if ctx else None
    if meta is not None:
        carrier = meta.model_dump(by_alias=True) if hasattr(meta, "model_dump") else dict(meta)
    with _tracer.start_as_current_span(f"dms {name}", context=propagate.extract(carrier),
                                       kind=trace.SpanKind.SERVER):
        yield
# @stub
#| def _traced(ctx: Context | None, name: str):  # TODO: extract trace context from ctx.request_context.meta
#|     from contextlib import nullcontext
#|
#|     return nullcontext()
# @end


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
        # @lab 8 Initialise telemetry for the shared HTTP service.
        from platform_kit.telemetry import init_telemetry
        init_telemetry("dms-mcp")
        # @end
        mcp.run(transport="streamable-http", host=os.getenv("HOST", "127.0.0.1"),
                port=int(os.getenv("PORT", "8100")), stateless_http=True)


if __name__ == "__main__":
    main()
