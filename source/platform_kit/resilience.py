# @file 6
"""Model resilience: retry 429/5xx with backoff and jitter, and report what's left as a clear, traceable error.

By default the Gen AI SDK makes ONE attempt: a single 429 RESOURCE_EXHAUSTED from Vertex AI fails the whole turn
with a stack trace. This module is the platform's answer, following Google's "reduce 429 errors" guidance:

1. Smart retries: exponential backoff with jitter on 408/429/500/502/503/504, set on every model request.
2. Optional Priority PayGo: VERTEX_SHARED_REQUEST_TYPE=priority adds Vertex's request-type header.
3. When retries run out: one structured `model_error` log record (agent, model, location, attempts, hints, an
   error id) and, for capacity errors, an honest reply instead of a crash, so a calling agent (or the A2A
   client) gets text it can act on.

Global routing (GOOGLE_CLOUD_LOCATION=global) and failover to another model (MODEL_FALLBACK) are configured
elsewhere; see docs/configuration.md.

    MODEL_RETRY_ATTEMPTS        default 5 (1 disables retries), including the first attempt
    MODEL_RETRY_INITIAL_DELAY   default 2.0 seconds, doubled each retry
    MODEL_RETRY_MAX_DELAY       default 30.0 seconds per wait
    VERTEX_SHARED_REQUEST_TYPE  optional; "priority" requests Priority PayGo (Vertex AI only)
"""
from __future__ import annotations

import json
import logging
import os
import uuid
from typing import Any

from google.adk.models.llm_response import LlmResponse
from google.adk.plugins import BasePlugin
from google.genai import errors, types

log = logging.getLogger("platform.model")

RETRY_STATUS_CODES = [408, 429, 500, 502, 503, 504]
CAPACITY_CODES = {429, 503}
HINTS = {
    429: [
        "Quota or shared capacity is exhausted for this model and region; the retries didn't outlast it.",
        "Use GOOGLE_CLOUD_LOCATION=global so Vertex routes to a region with capacity.",
        "Set MODEL_FALLBACK to fail over to another model on 429.",
        "For user-facing traffic, VERTEX_SHARED_REQUEST_TYPE=priority (Priority PayGo) or Provisioned Throughput.",
        "Cut request volume: fewer tool round trips per turn, shorter prompts, and smoother bursts (eval runs).",
        "Quotas: https://console.cloud.google.com/iam-admin/quotas  "
        "Errors: https://cloud.google.com/vertex-ai/generative-ai/docs/error-code-429",
    ],
    503: ["The model service is overloaded or unavailable; retry later or set MODEL_FALLBACK."],
}


def retry_options() -> types.HttpRetryOptions:
    """The platform retry policy, read from the environment when called."""
    return types.HttpRetryOptions(
        attempts=max(1, int(os.getenv("MODEL_RETRY_ATTEMPTS", "5"))),
        initial_delay=float(os.getenv("MODEL_RETRY_INITIAL_DELAY", "2.0")),
        max_delay=float(os.getenv("MODEL_RETRY_MAX_DELAY", "30.0")),
        exp_base=2.0,
        jitter=1.0,
        http_status_codes=RETRY_STATUS_CODES,
    )


def apply_request_policy(llm_request: Any) -> None:
    """Add retry options (unless the request has its own) and the optional Priority PayGo header."""
    llm_request.config = llm_request.config or types.GenerateContentConfig()
    http = llm_request.config.http_options = llm_request.config.http_options or types.HttpOptions()
    http.retry_options = http.retry_options or retry_options()
    if request_type := os.getenv("VERTEX_SHARED_REQUEST_TYPE"):
        http.headers = {**(http.headers or {}), "X-Vertex-AI-LLM-Shared-Request-Type": request_type}


def describe_model_error(error: Exception, *, agent: str, model: str | None, ctx: Any = None,
                         attempts: int | None = None) -> dict:
    """A structured record of a failed model call: what failed, where, after how many tries, and what to do."""
    code = getattr(error, "code", None)
    record = {
        "kind": "model_error", "error_id": uuid.uuid4().hex[:12],
        "code": code, "status": getattr(error, "status", None) or type(error).__name__,
        "message": getattr(error, "message", None) or str(error).strip().splitlines()[-1][:300],
        "agent": agent, "model": model,
        "project": os.getenv("GOOGLE_CLOUD_PROJECT"), "location": os.getenv("GOOGLE_CLOUD_LOCATION"),
        "attempts": attempts, "hints": HINTS.get(code, []),
    }
    if ctx is not None:
        session = getattr(ctx, "session", None)
        record.update(app=getattr(session, "app_name", None), session=getattr(session, "id", None),
                      invocation=getattr(ctx, "invocation_id", None))
    return record


def capacity_reply(record: dict) -> LlmResponse:
    """What the agent says instead of crashing. Honest: it names the failure and claims nothing was done."""
    text = (f"I couldn't finish this step: the AI model is over capacity right now ({record['code']} "
            f"{record['status']} from {record['model']}, after {record['attempts']} attempts). I stopped here and "
            f"took no further action in this step. Please try again in a minute. Reference: {record['error_id']}.")
    # No error_code: some consumers (AgentTool, the A2A converter) drop or fail on error events, and the point
    # is that the caller reads this text. The structured record travels in custom_metadata instead.
    return LlmResponse(content=types.Content(role="model", parts=[types.Part(text=text)]),
                       custom_metadata={"model_error": record})


async def handle_model_error(callback_context: Any, llm_request: Any, error: Exception) -> LlmResponse | None:
    """Log every model error with context; turn capacity errors (429/503) into an honest reply."""
    if not isinstance(error, errors.APIError):
        return None                                   # cancellations, bugs: let them propagate unchanged
    http = llm_request.config.http_options if llm_request.config else None
    attempts = http.retry_options.attempts if http and http.retry_options else 1
    record = describe_model_error(error, agent=callback_context.agent_name, model=llm_request.model,
                                  ctx=callback_context, attempts=attempts)
    log.error(json.dumps(record, default=str))
    return capacity_reply(record) if error.code in CAPACITY_CODES else None


async def ensure_request_policy(callback_context: Any, llm_request: Any) -> None:
    """Agent-level before_model_callback for agents served without the platform plugins (the parts agent)."""
    apply_request_policy(llm_request)
    return None


class ModelResiliencePlugin(BasePlugin):
    """Platform plugin: retry policy on every model request, and detailed, recoverable capacity errors."""

    def __init__(self, name: str = "model_resilience") -> None:
        super().__init__(name=name)

    async def before_model_callback(self, *, callback_context, llm_request):
        apply_request_policy(llm_request)
        return None

    async def on_model_error_callback(self, *, callback_context, llm_request, error):
        return await handle_model_error(callback_context, llm_request, error)
