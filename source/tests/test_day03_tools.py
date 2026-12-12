# @file 3
"""Day 3: MCP toolset, OpenAPI toolset, confirmation policy, agent-as-tool."""
from __future__ import annotations

from google.adk.tools import AgentTool
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.openapi_tool import OpenAPIToolset

from dms_mcp import data
from warranty_claim import agent as desk
from warranty_claim import tools
from warranty_claim.config import Settings


def test_dms_data_coverage_rules():
    assert data.check_coverage("SAMPLE00000000001", "transmission", 42000)["covered"] is True
    assert data.check_coverage("SAMPLE00000000002", "transmission", 71500)["covered"] is False


def test_dms_server_tools_run():
    from dms_mcp import server

    assert server.get_vehicle("SAMPLE00000000001")["vin"] == "SAMPLE00000000001"
    assert server.check_coverage("SAMPLE00000000001", "transmission", 42000)["covered"] is True


async def test_dms_mcp_server_lists_tools_over_stdio():
    toolset = tools.dms_toolset(Settings())
    assert isinstance(toolset, McpToolset)
    try:
        names = sorted(t.name for t in await toolset.get_tools())
    finally:
        await toolset.close()
    assert names == sorted(tools.DMS_TOOLS)


async def test_labor_openapi_toolset_snake_cases_operation_ids():
    toolset = tools.labor_toolset(Settings())
    assert isinstance(toolset, OpenAPIToolset)
    names = sorted(t.name for t in await toolset.get_tools())
    assert names == ["get_labor_operation", "search_labor_operations"]


def test_confirmation_only_above_threshold():
    assert tools.needs_confirmation(amount_usd=2500.0, threshold=1000, vin="x") is True
    assert tools.needs_confirmation(amount_usd=250.0, threshold=1000) is False


def test_submit_tool_takes_its_threshold_from_settings():
    tool = tools.submit_claim_tool(Settings(confirm_above_usd=50))
    assert tool.name == "submit_claim"
    assert tool._require_confirmation(amount_usd=100.0) is True


def test_desk_tools_include_mcp_openapi_submit_and_agent_tool():
    root = desk.build_app().root_agent
    kinds = {type(t).__name__ for t in root.tools}
    assert {"McpToolset", "OpenAPIToolset", "FunctionTool", "AgentTool"} <= kinds
    agent_tools = [t for t in root.tools if isinstance(t, AgentTool)]
    assert any(t.agent.name == "coverage_explainer" for t in agent_tools)
    assert all(a.name != "coverage_explainer" for a in root.sub_agents)
