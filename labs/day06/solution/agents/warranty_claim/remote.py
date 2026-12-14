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
    return {"tenant_id": tenant, "user_id": ctx.user_id, "session_id": ctx.session.id}


def parts_lookup_tool(settings: Settings) -> AgentTool:
    """Wrap the remote agent in AgentTool so the desk keeps control of the conversation."""
    remote = RemoteA2aAgent(
        name="parts_lookup",
        description="Shared OEM parts catalog: maps diagnostic codes to parts, prices and availability.",
        agent_card=f"{settings.parts_agent_url}{AGENT_CARD_PATH}",
        a2a_request_meta_provider=partial(tenant_metadata, tenant=settings.tenant),
        timeout=settings.parts_timeout_s,
    )
    return AgentTool(agent=remote)
