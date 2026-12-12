# @file 10
"""Model routing as platform policy: use cases ask for a *class* of model, the platform picks the model.

    MODEL_FAST       default "gemini-3.5-flash"
    MODEL_REASONING  default: same as fast.  e.g. "claude-sonnet-4-6" (Claude on Vertex, native),
                     "litellm:anthropic/claude-sonnet-4-6" (via LiteLLM, needs ANTHROPIC_API_KEY),
                     "apigee/gemini/v1/gemini-3.5-flash" (through an Apigee model gateway)
    MODEL_FALLBACK   optional comma list; wraps the choice in FallbackModel (fails over on 429/5xx)
"""
from __future__ import annotations

import os
from typing import Any

from google.adk.models import BaseLlm

DEFAULTS = {"fast": "gemini-3.5-flash"}


def _one(spec: str) -> str | BaseLlm:
    # @lab 10 "litellm:<provider/model>" -> LiteLlm(model=...); anything else stays a registry string (gemini-*, claude-*, apigee/*).
    spec = spec.strip()
    if spec.startswith("litellm:"):
        from google.adk.models.lite_llm import LiteLlm
        return LiteLlm(model=spec.removeprefix("litellm:"))
    return spec
    # @stub
    #| return spec
    # @end


def resolve_model(model_class: str, default: str | None = None) -> str | BaseLlm:
    """Return a model string or BaseLlm for a model class such as "fast" or "reasoning".

    Platform variables (MODEL_FAST, MODEL_REASONING) win over the use case's own `default`, so the platform can
    reroute every tenant without a code change.
    """
    fast = os.getenv("MODEL_FAST") or default or os.getenv("WARRANTY_MODEL") or DEFAULTS["fast"]
    spec = os.getenv(f"MODEL_{model_class.upper()}") or fast
    chosen = _one(spec)
    # @lab 10 If MODEL_FALLBACK is set, return FallbackModel(models=[chosen, *fallbacks]).
    fallbacks = [s for s in os.getenv("MODEL_FALLBACK", "").split(",") if s.strip()]
    if fallbacks:
        from google.adk.models import FallbackModel
        return FallbackModel(models=[chosen, *[_one(s) for s in fallbacks]])
    # @end
    return chosen


def litellm_from_config(model: str = "anthropic/claude-sonnet-4-6") -> BaseLlm:
    """For YAML `model_code:` references."""
    from google.adk.models.lite_llm import LiteLlm
    return LiteLlm(model=model)


# @lab 10 keep
# YAML `model_code: {name: platform_kit.models.FAST}` looks the name up with getattr() and does not call it.
# A module __getattr__ (PEP 562) resolves it at lookup time, so nothing reads the environment at import.
_MODEL_CLASSES = {"FAST": "fast", "REASONING": "reasoning"}


def __getattr__(name: str) -> Any:
    if name in _MODEL_CLASSES:
        return resolve_model(_MODEL_CLASSES[name])
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
# @end
