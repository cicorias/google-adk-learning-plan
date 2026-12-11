"""The shared parts-lookup agent, consumed over A2A."""
from __future__ import annotations

from typing import Any

from google.adk.a2a.agent import RemoteA2aAgent
from google.adk.tools import AgentTool

from . import config

AGENT_CARD_PATH = "/.well-known/agent-card.json"


def tenant_metadata(ctx: Any, message: Any) -> dict[str, Any]:
    """Forward who is asking with every A2A request, so the shared service can scope and audit it."""
    return {"tenant_id": config.TENANT, "user_id": ctx.user_id, "session_id": ctx.session.id}


def parts_lookup_tool() -> AgentTool:
    """Wrap the remote agent in AgentTool so the desk keeps control of the conversation."""
    remote = RemoteA2aAgent(
        name="parts_lookup",
        description="Shared OEM parts catalog: maps diagnostic codes to parts, prices and availability.",
        agent_card=f"{config.PARTS_AGENT_URL}{AGENT_CARD_PATH}",
        a2a_request_meta_provider=tenant_metadata,
    )
    return AgentTool(agent=remote)
