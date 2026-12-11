"""Model routing as platform policy: use cases ask for a *class* of model, the platform picks the model.

    MODEL_FAST       default "gemini-3.5-flash"
    MODEL_REASONING  default: same as fast.  e.g. "claude-sonnet-4-6" (Claude on Vertex, native),
                     "litellm:anthropic/claude-sonnet-4-6" (via LiteLLM, needs ANTHROPIC_API_KEY),
                     "apigee/gemini/v1/gemini-3.5-flash" (through an Apigee model gateway)
    MODEL_FALLBACK   optional comma list; wraps the choice in FallbackModel (fails over on 429/5xx)
"""
from __future__ import annotations

import os

from google.adk.models import BaseLlm

DEFAULTS = {"fast": "gemini-3.5-flash"}


def _one(spec: str) -> str | BaseLlm:
    spec = spec.strip()
    if spec.startswith("litellm:"):
        from google.adk.models.lite_llm import LiteLlm
        return LiteLlm(model=spec.removeprefix("litellm:"))
    return spec


def resolve_model(model_class: str) -> str | BaseLlm:
    """Return a model string or BaseLlm for a model class such as "fast" or "reasoning"."""
    fast = os.getenv("MODEL_FAST") or os.getenv("WARRANTY_MODEL") or DEFAULTS["fast"]
    spec = os.getenv(f"MODEL_{model_class.upper()}") or fast
    chosen = _one(spec)
    fallbacks = [s for s in os.getenv("MODEL_FALLBACK", "").split(",") if s.strip()]
    if fallbacks:
        from google.adk.models import FallbackModel
        return FallbackModel(models=[chosen, *[_one(s) for s in fallbacks]])
    return chosen


def litellm_from_config(model: str = "anthropic/claude-sonnet-4-6") -> BaseLlm:
    """For YAML `model_code:` references."""
    from google.adk.models.lite_llm import LiteLlm
    return LiteLlm(model=model)


# Ready-made model objects for YAML `model_code:` references. ADK imports these by dotted name; it does not call them.
FAST = resolve_model("fast")
REASONING = resolve_model("reasoning")
