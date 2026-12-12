"""The shared parts-lookup agent, consumed over A2A."""
from __future__ import annotations

from functools import partial
from typing import Any

from google.adk.a2a.agent import RemoteA2aAgent
from google.adk.tools import AgentTool

from .config import Settings

AGENT_CARD_PATH = "/.well-known/agent-card.json"


def tenant_metadata(ctx: Any, message: Any, *, tenant: str) -> dict[str, Any]:
    """Forward who is asking with every A2A request, so the shared service can scope and audit it.

    ADK calls this as provider(ctx, request); `tenant` is bound with functools.partial in parts_lookup_tool.
    """
    # TODO(lab 4): Return tenant_id, user_id and session_id as A2A request metadata.
    return {}


def parts_lookup_tool(settings: Settings) -> AgentTool:
    """Wrap the remote agent in AgentTool so the desk keeps control of the conversation."""
    # TODO(lab 4): Build a RemoteA2aAgent from settings.parts_agent_url's card and wrap it in AgentTool.
    raise NotImplementedError("return AgentTool(agent=RemoteA2aAgent(...))")
