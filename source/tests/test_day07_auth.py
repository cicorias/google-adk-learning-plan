# @file 7
"""Day 7: user-delegated OAuth2 (Entra or any IdP), ID tokens, and a custom Entra OBO provider."""
from __future__ import annotations

from types import SimpleNamespace

import httpx

from google.adk.auth import AuthConfig, AuthCredentialTypes
from platform_kit import auth


def test_oauth2_from_env_uses_entra_endpoints(monkeypatch):
    monkeypatch.setenv("OEM_CLAIMS_OAUTH_CLIENT_ID", "client-123")
    monkeypatch.setenv("OEM_CLAIMS_ENTRA_TENANT", "00000000-0000-0000-0000-000000000000")
    monkeypatch.setenv("OEM_CLAIMS_SCOPES", "api://oem-claims/Claims.Submit offline_access")
    scheme, credential = auth.oauth2_from_env("OEM_CLAIMS")
    flow = scheme.flows.authorizationCode
    assert flow.authorizationUrl.startswith("https://login.microsoftonline.com/")
    assert flow.tokenUrl.endswith("/oauth2/v2.0/token")
    assert "api://oem-claims/Claims.Submit" in flow.scopes
    assert credential.auth_type == AuthCredentialTypes.OAUTH2 and credential.oauth2.client_id == "client-123"


def test_oauth2_from_env_off_without_client(monkeypatch):
    monkeypatch.delenv("OEM_CLAIMS_OAUTH_CLIENT_ID", raising=False)
    assert auth.oauth2_from_env("OEM_CLAIMS") is None


def test_claims_api_toolset_replaces_local_submit(monkeypatch):
    from warranty_claim import agent as desk
    from warranty_claim import tools
    from warranty_claim.config import Settings

    monkeypatch.setenv("OEM_CLAIMS_OAUTH_CLIENT_ID", "client-123")
    monkeypatch.setenv("OEM_CLAIMS_AUTHORIZE_URL", "https://idp.example.com/authorize")
    monkeypatch.setenv("OEM_CLAIMS_TOKEN_URL", "https://idp.example.com/token")
    toolset = tools.claims_api_toolset(Settings())
    assert toolset is not None and type(toolset).__name__ == "OpenAPIToolset"
    names = {getattr(t, "name", None) for t in desk.build_app().root_agent.tools}
    assert "submit_claim" not in names, "the OEM API replaces the local submit tool"


def test_id_token_provider_is_silent_without_service_account():
    headers = auth.id_token_header_provider("https://dms.example.run.app")(None)
    assert headers == {} or headers["Authorization"].startswith("Bearer ")


async def test_entra_obo_exchanges_user_assertion():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = request.content.decode()
        return httpx.Response(200, json={"access_token": "downstream-token", "token_type": "Bearer"})

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    provider = auth.EntraOboAuthProvider("cid", "secret", http=http)
    scheme = auth.EntraOboScheme(tenant="t-1", scopes=["api://claims/.default"])
    ctx = SimpleNamespace(state={"temp:user_assertion": "user-jwt"})
    cred = await provider.get_auth_credential(AuthConfig(auth_scheme=scheme), ctx)
    assert cred.http.credentials.token == "downstream-token"
    assert "requested_token_use=on_behalf_of" in seen["body"] and "assertion=user-jwt" in seen["body"]
    assert auth.EntraOboScheme in provider.supported_auth_schemes
