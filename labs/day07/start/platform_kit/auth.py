"""Identity helpers the platform provides: user-delegated OAuth2, service-to-service ID tokens, Entra OBO.

ADK has no native Entra ID support; Entra is just a standards-compliant OAuth2/OIDC authorization server.
"""
from __future__ import annotations

import os
import time
from collections.abc import Callable
from typing import Any

import httpx
from fastapi.openapi.models import OAuth2, OAuthFlowAuthorizationCode, OAuthFlows
from google.adk.auth import AuthCredential, AuthCredentialTypes, OAuth2Auth
from google.adk.auth.auth_credential import HttpAuth, HttpCredentials
from google.adk.auth.auth_schemes import CustomAuthScheme
from google.adk.auth.base_auth_provider import BaseAuthProvider
from pydantic import Field

ENTRA = "https://login.microsoftonline.com/{tenant}/oauth2/v2.0/{endpoint}"


def oauth2_from_env(prefix: str) -> tuple[OAuth2, AuthCredential] | None:
    """Authorization-code (3-legged) OAuth2 scheme + client credential from <PREFIX>_* variables.

    <PREFIX>_OAUTH_CLIENT_ID / _OAUTH_CLIENT_SECRET   required
    <PREFIX>_ENTRA_TENANT                              Entra tenant id -> Microsoft endpoints, or:
    <PREFIX>_AUTHORIZE_URL / _TOKEN_URL                any OAuth2 authorization server
    <PREFIX>_SCOPES                                    space-separated scopes
    """
    client_id = os.getenv(f"{prefix}_OAUTH_CLIENT_ID")
    if not client_id:
        return None
    # TODO(lab 7): Build an OAuth2 authorization-code scheme (Entra endpoints if <PREFIX>_ENTRA_TENANT is set) and an OAUTH2 AuthCredential.
    return None


def id_token_header_provider(audience: str) -> Callable[[Any], dict[str, str]]:
    """McpToolset/OpenAPI header_provider that sends a Google ID token (Cloud Run service-to-service).

    Works where ADC is a service account (Cloud Run, GKE Workload Identity, impersonation). With user ADC
    locally it sends nothing, which is fine for unauthenticated local servers.
    """
    cache: dict[str, Any] = {"token": None, "exp": 0.0}

    def provider(_ctx: Any) -> dict[str, str]:
        # TODO(lab 7): Fetch (and cache ~50 min) an ID token for `audience` with google.oauth2.id_token.fetch_id_token.
        return {}

    return provider


class EntraOboScheme(CustomAuthScheme):
    """Exchange the signed-in user's Entra token for a downstream API token (on-behalf-of flow)."""

    type_: str = Field(default="entra_obo", alias="type")
    tenant: str
    scopes: list[str]


class EntraOboAuthProvider(BaseAuthProvider):
    """Custom ADK auth provider for Microsoft Entra on-behalf-of (OBO). ADK has none built in.

    The platform gateway validates the user's Entra token and puts it in state["temp:user_assertion"].
    Register once at startup:  CredentialManager.register_auth_provider(EntraOboAuthProvider(...))
    """

    def __init__(self, client_id: str, client_secret: str, http: httpx.AsyncClient | None = None) -> None:
        self.client_id, self.client_secret = client_id, client_secret
        self.http = http or httpx.AsyncClient(timeout=10)

    @property
    def supported_auth_schemes(self) -> tuple[type, ...]:
        return (EntraOboScheme,)

    async def get_auth_credential(self, auth_config: Any, context: Any) -> AuthCredential | None:
        # TODO(lab 7): POST the OBO grant (jwt-bearer, requested_token_use=on_behalf_of) and return an HTTP bearer credential.
        return None


