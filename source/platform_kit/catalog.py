# @file 11
"""Resolve manifest refs (catalog://kind/name) to toolsets and remote agents, with platform headers and auth."""
from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

TREE = Path(__file__).resolve().parent.parent


@lru_cache(maxsize=1)
def _catalog() -> dict:
    return yaml.safe_load((Path(__file__).parent / "catalog.yaml").read_text(encoding="utf-8"))


def entry(ref: str) -> dict:
    kind, _, name = ref.removeprefix("catalog://").partition("/")
    try:
        return _catalog()[kind][name]
    except KeyError:
        raise KeyError(f"unknown catalog ref {ref!r}") from None


def _url(e: dict) -> str:
    return os.getenv(e.get("url_env", ""), "") or e.get("default_url", "")


def tenant_headers(manifest: Any):
    """header_provider: tenant/use-case identity on every outbound call, plus a Google ID token if available."""
    from platform_kit.auth import id_token_header_provider

    def build(audience: str):
        id_token = id_token_header_provider(audience) if audience.startswith("https://") else None

        def provider(ctx: Any) -> dict[str, str]:
            headers = {"X-Tenant-Id": manifest.metadata.tenant, "X-Use-Case": manifest.metadata.name}
            if ctx is not None and getattr(ctx, "session", None) is not None:
                headers["X-Session-Id"] = ctx.session.id
            if id_token:
                headers.update(id_token(ctx))
            return headers

        return provider

    return build


def toolset(ref: Any, headers) -> Any:
    from google.adk.tools.mcp_tool import McpToolset, StdioConnectionParams, StreamableHTTPConnectionParams
    from google.adk.tools.openapi_tool import OpenAPIToolset

    e = entry(ref.ref)
    url = _url(e)
    if ref.type == "mcp":
        if url:
            return McpToolset(connection_params=StreamableHTTPConnectionParams(url=url),
                              tool_filter=ref.filter, header_provider=headers(url))
        from mcp import StdioServerParameters

        server = StdioServerParameters(command=sys.executable, args=[str(TREE / e["stdio"])], cwd=str(TREE))
        return McpToolset(connection_params=StdioConnectionParams(server_params=server, timeout=20),
                          tool_filter=ref.filter)
    spec = (TREE / e["spec"]).read_text(encoding="utf-8").replace(e.get("default_url", "\0"), url)
    return OpenAPIToolset(spec_str=spec, spec_str_type="yaml", tool_filter=ref.filter,
                          header_provider=headers(url),
                          allow_private_network_access=url.startswith(("http://127.", "http://localhost")))


def a2a_agent(ref: Any, manifest: Any):
    from google.adk.a2a.agent import RemoteA2aAgent

    e = entry(ref.ref)

    def meta(ctx: Any, _message: Any) -> dict[str, Any]:
        return {"tenant_id": manifest.metadata.tenant, "use_case": manifest.metadata.name,
                "user_id": ctx.user_id, "session_id": ctx.session.id}

    url = _url(e)
    factory = None
    if url.startswith("https://"):  # private Cloud Run service: authenticate with an ID token
        from platform_kit.auth import a2a_client_factory
        factory = a2a_client_factory(url)
    return RemoteA2aAgent(name=ref.name, description=e.get("description", ref.name),
                          agent_card=f"{url}/.well-known/agent-card.json", a2a_request_meta_provider=meta,
                          a2a_client_factory=factory)


def a2a_tool(ref: Any, manifest: Any):
    from google.adk.tools import AgentTool

    return AgentTool(agent=a2a_agent(ref, manifest))
