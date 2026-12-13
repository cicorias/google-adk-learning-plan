# @file 11
"""One container image, five roles. SERVICE (or argv[1]) picks what runs:

    claim   the manifest-built use case behind ADK's FastAPI server (get_fast_api_app)
    parts   the shared parts agent over A2A
    dms     the mock DMS MCP server (Streamable HTTP)
    labor   the labor-times REST API
    oem     the mock OEM claims API

    python -m services.entry claim        # locally (from the tree root)
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

TREE = Path(__file__).resolve().parent.parent
for p in (str(TREE), str(TREE / "agents")):
    if p not in sys.path:
        sys.path.insert(0, p)


def _manifest_path() -> str:
    return os.getenv("MANIFEST", str(TREE / "usecases" / "warranty-claim" / "manifest.yaml"))


def _audit_to_stdout() -> None:
    """Print AuditPlugin records (one JSON object per line) to stdout; Cloud Run sends stdout to Cloud Logging.

    The plugin logs at INFO, and Python drops INFO records unless something configures a handler.
    """
    import logging

    from platform_kit.plugins import AUDIT_LOGGER

    audit = logging.getLogger(AUDIT_LOGGER)
    if not audit.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter("%(message)s"))
        audit.addHandler(handler)
        audit.setLevel(logging.INFO)


def claim_app():
    """Build the FastAPI app for the manifest's use case. Telemetry first, then the app."""
    from platform_kit.manifest import load_manifest
    from platform_kit.telemetry import init_telemetry

    init_telemetry(os.getenv("OTEL_SERVICE_NAME", "warranty-claim"))
    _audit_to_stdout()
    manifest_path = _manifest_path()
    manifest, _ = load_manifest(manifest_path)

    # get_fast_api_app serves every package in agents_dir, so give it a dir with exactly one: the use case,
    # named after the tenant-qualified app name (folder name == App.name).
    # @lab 11 Write a one-package agents dir: <tmp>/<app_name>/{__init__.py, agent.py} where agent.py calls build_app.
    agents_dir = Path(tempfile.mkdtemp(prefix="agents-"))
    pkg = agents_dir / manifest.app_name
    pkg.mkdir()
    (pkg / "__init__.py").write_text("from . import agent  # noqa: F401\n")
    (pkg / "agent.py").write_text(
        "from platform_kit.manifest import build_app\n"
        f"app = build_app({manifest_path!r})\n")
    # @stub
    #| agents_dir = Path(tempfile.mkdtemp(prefix="agents-"))
    # @end

    from google.adk.cli.fast_api import get_fast_api_app

    return get_fast_api_app(
        agents_dir=str(agents_dir), web=os.getenv("WITH_UI", "") == "1",
        session_service_uri=os.getenv("SESSION_SERVICE_URI") or None,     # agentengine://... in the cloud
        artifact_service_uri=os.getenv("ARTIFACT_SERVICE_URI") or None,   # gs://bucket
        memory_service_uri=os.getenv("MEMORY_SERVICE_URI") or None,       # agentengine://... (Memory Bank)
        allow_origins=[o for o in os.getenv("ALLOW_ORIGINS", "").split(",") if o],
        otel_to_cloud=False,                                              # init_telemetry already did it
    )


def main() -> None:
    import uvicorn

    service = (sys.argv[1] if len(sys.argv) > 1 else os.getenv("SERVICE", "claim")).lower()
    host = os.getenv("HOST", "0.0.0.0" if os.getenv("K_SERVICE") else "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    if service == "claim":
        uvicorn.run(claim_app(), host=host, port=port)
    elif service == "parts":
        uvicorn.run("parts_agent.agent:a2a_app", host=host, port=port)
    elif service == "dms":
        os.environ.setdefault("HOST", host)
        sys.argv = ["dms", "streamable-http"]
        from dms_mcp.server import main as dms_main
        dms_main()
    elif service == "labor":
        uvicorn.run("labor_api.app:app", host=host, port=port)
    elif service == "oem":
        uvicorn.run("oem_claims.app:app", host=host, port=port)
    else:
        raise SystemExit(f"unknown SERVICE {service!r}")


if __name__ == "__main__":
    main()
