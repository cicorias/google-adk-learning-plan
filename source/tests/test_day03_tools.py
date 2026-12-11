# @file 3
"""Day 3: MCP toolset, OpenAPI toolset, confirmation policy, agent-as-tool."""
from __future__ import annotations

from google.adk.tools import AgentTool
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.openapi_tool import OpenAPIToolset

from dms_mcp import data
from warranty_claim import agent as desk
from warranty_claim import tools


def test_dms_data_coverage_rules():
    assert data.check_coverage("SAMPLE00000000001", "transmission", 42000)["covered"] is True
    assert data.check_coverage("SAMPLE00000000002", "transmission", 71500)["covered"] is False


async def test_dms_mcp_server_lists_tools_over_stdio():
    toolset = tools.dms_toolset()
    assert isinstance(toolset, McpToolset)
    try:
        names = sorted(t.name for t in await toolset.get_tools())
    finally:
        await toolset.close()
    assert names == sorted(tools.DMS_TOOLS)


async def test_labor_openapi_toolset_snake_cases_operation_ids():
    toolset = tools.labor_toolset()
    assert isinstance(toolset, OpenAPIToolset)
    names = sorted(t.name for t in await toolset.get_tools())
    assert names == ["get_labor_operation", "search_labor_operations"]


def test_confirmation_only_above_threshold():
    assert tools.needs_confirmation(amount_usd=2500.0, vin="x") is True
    assert tools.needs_confirmation(amount_usd=250.0) is False


def test_desk_tools_include_mcp_openapi_submit_and_agent_tool():
    kinds = {type(t).__name__ for t in desk.root_agent.tools}
    assert {"McpToolset", "OpenAPIToolset", "FunctionTool", "AgentTool"} <= kinds
    agent_tools = [t for t in desk.root_agent.tools if isinstance(t, AgentTool)]
    assert any(t.agent.name == "coverage_explainer" for t in agent_tools)
    assert all(a.name != "coverage_explainer" for a in desk.root_agent.sub_agents)
