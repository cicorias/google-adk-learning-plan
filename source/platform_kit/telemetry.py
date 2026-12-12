# @file 8
"""Platform telemetry bootstrap. Call init_telemetry() BEFORE building any ADK app or runner.

Exporter choice (first match wins):
  OTEL_EXPORTER_OTLP_ENDPOINT set  -> OTLP/HTTP (handled by ADK's maybe_set_otel_providers)
  TRACE_TO_CLOUD=1                 -> Cloud Trace / Logging / Monitoring via telemetry.googleapis.com
  otherwise                        -> local JSONL file (TRACE_FILE, default .traces/spans.jsonl);
                                      read it with `mise run traces`
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from collections.abc import Sequence

from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult

_export_lock = threading.Lock()
_init_lock = threading.Lock()
_initialized = False   # OTel providers are process-wide by design, so "already set up" is process state too


class JsonlSpanExporter(SpanExporter):
    """Appends one JSON object per finished span. Good enough to reconstruct what an agent did."""

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        with _export_lock, self.path.open("a", encoding="utf-8") as f:
            for s in spans:
                ctx = s.get_span_context()
                f.write(json.dumps({
                    "trace_id": format(ctx.trace_id, "032x"), "span_id": format(ctx.span_id, "016x"),
                    "parent_id": format(s.parent.span_id, "016x") if s.parent else None,
                    "name": s.name, "kind": str(s.kind).split(".")[-1],
                    "service": s.resource.attributes.get("service.name"),
                    "start_ns": s.start_time, "end_ns": s.end_time,
                    "status": str(s.status.status_code).split(".")[-1],
                    "attributes": {k: v if isinstance(v, (str, int, float, bool)) else str(v)
                                   for k, v in (s.attributes or {}).items()},
                }, default=str) + "\n")
        return SpanExportResult.SUCCESS

    def shutdown(self) -> None:  # noqa: D401
        return None


def init_telemetry(service_name: str) -> None:
    """Idempotent and thread-safe. Sets global providers, W3C propagation and outbound httpx instrumentation."""
    global _initialized
    with _init_lock:
        if _initialized:
            return
        _setup(service_name)
        _initialized = True


def _setup(service_name: str) -> None:
    # Prompts and tool payloads stay out of spans unless explicitly allowed (platform policy).
    os.environ.setdefault("ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS", "false")
    os.environ.setdefault("OTEL_SERVICE_NAME", service_name)
    resource = Resource.create({
        "service.name": os.environ["OTEL_SERVICE_NAME"],
        "tenant.id": os.getenv("TENANT_ID", "oem-na"),
        "usecase.id": os.getenv("USECASE_ID", "warranty-claim"),
        "deployment.flight": os.getenv("FLIGHT", "local"),
    })

    from google.adk.telemetry.setup import OTelHooks, maybe_set_otel_providers

    hooks: list[OTelHooks] = []
    if os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT") or os.getenv("OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"):
        pass  # ADK adds OTLP exporters from the standard env vars
    elif os.getenv("TRACE_TO_CLOUD", "").lower() in {"1", "true", "yes"}:
        import google.auth
        from google.adk.telemetry.google_cloud import get_gcp_exporters, get_gcp_resource

        creds, project = google.auth.default()
        hooks.append(get_gcp_exporters(enable_cloud_tracing=True, enable_cloud_metrics=True,
                                       enable_cloud_logging=True, google_auth=(creds, project)))
        resource = resource.merge(get_gcp_resource(project))
    else:
        # @lab 8 Local default: add OTelHooks with a SimpleSpanProcessor(JsonlSpanExporter(TRACE_FILE)).
        path = os.getenv("TRACE_FILE", ".traces/spans.jsonl")
        hooks.append(OTelHooks(span_processors=[SimpleSpanProcessor(JsonlSpanExporter(path))]))
        # @stub
        #| pass
        # @end
    maybe_set_otel_providers(hooks, otel_resource=resource)

    # @lab 8 Instrument httpx so outbound A2A/OpenAPI/MCP-HTTP calls carry W3C traceparent (ADK only does this on Agent Runtime).
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor

    HTTPXClientInstrumentor().instrument()
    # @end
