# @file 1
"""Use-case settings (see .env.example at the repo root).

`Settings()` reads the environment when it is constructed, not when this module is imported. Factories such
as `agent.build_app(settings)` take a Settings object, so tests and other hosts pass their own values instead
of patching environment variables and reloading modules.
"""
from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed, immutable use-case settings. Field names map to environment variables (case-insensitive)."""

    model_config = SettingsConfigDict(frozen=True, extra="ignore", validate_by_name=True)

    model: str = Field("gemini-3.5-flash", validation_alias="WARRANTY_MODEL")
    tenant: str = Field("oem-na", validation_alias="TENANT_ID")
    # @lab 3 keep
    confirm_above_usd: float = 1000.0
    dms_mcp_url: str = ""                       # empty -> spawn the DMS MCP server over stdio
    labor_api_url: str = "http://127.0.0.1:8300"
    # @end
    # @lab 4 keep
    parts_agent_url: str = "http://127.0.0.1:8200"
    parts_timeout_s: float = 120.0              # A2A httpx timeout (ADK default 600 s); bounds silence, not total time
    # @end
    # @lab 7 keep
    oem_claims_url: str = "http://127.0.0.1:8400"
    # @end
