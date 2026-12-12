# @file 1
"""Offline test helpers: a scripted model so lessons can be checked without credentials."""
from __future__ import annotations

import itertools
import json
from collections.abc import AsyncGenerator
from typing import Any

from google.adk.agents import LlmAgent
from google.adk.models import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import InMemoryRunner
from google.genai import types

_ids = itertools.count(1)


def call(name: str, **args: Any) -> types.Part:
    """A function call the scripted model will emit."""
    return types.Part(function_call=types.FunctionCall(id=f"fc-{next(_ids)}", name=name, args=args))


def say(text: str) -> types.Part:
    return types.Part(text=text)


def as_json(obj: Any) -> types.Part:
    return types.Part(text=json.dumps(obj))


class ScriptedLlm(BaseLlm):
    """Returns one scripted step per model call. A step is a Part or a list of Parts."""

    model: str = "scripted"
    steps: list[Any] = []
    requests: list[LlmRequest] = []

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse]:
        self.requests.append(llm_request)
        step = self.steps.pop(0) if self.steps else say("(script finished)")
        parts = step if isinstance(step, list) else [step]
        yield LlmResponse(content=types.Content(role="model", parts=parts))


def script(agent: LlmAgent, *steps: Any) -> ScriptedLlm:
    """Replace an agent's model with a scripted one and return it (to inspect requests).

    Use it on a tree from a fresh `build_app()`, never on the module-level `app`, so tests don't leak into each other.
    """
    llm = ScriptedLlm(steps=list(steps), requests=[])
    agent.model = llm
    return llm


def find_agent(root: Any, name: str) -> LlmAgent:
    """Find an agent by name in sub_agents, AgentTools and Workflow graphs.

    Workflows copy agent nodes at construction, so script the copy found here, not the original object.
    """
    if getattr(root, "name", None) == name:
        return root
    graph = getattr(root, "graph", None)
    for node in getattr(graph, "nodes", []) or []:
        if getattr(node, "name", None) != getattr(root, "name", None) and (found := find_agent(node, name)):
            return found
    for child in getattr(root, "sub_agents", []) or []:
        found = find_agent(child, name)
        if found:
            return found
    for tool in getattr(root, "tools", []) or []:
        inner = getattr(tool, "agent", None)
        if inner is not None and (found := find_agent(inner, name)):
            return found
    return None  # type: ignore[return-value]


async def run_turn(runner: InMemoryRunner, text: str, *, user_id: str = "dealer-1",
                   session_id: str | None = None, state: dict | None = None) -> tuple[list, str]:
    """Send one user message; return (events, session_id)."""
    if session_id is None:
        session = await runner.session_service.create_session(app_name=runner.app_name, user_id=user_id,
                                                              state=state or {})
        session_id = session.id
    events = []
    async for event in runner.run_async(user_id=user_id, session_id=session_id,
                                        new_message=types.Content(role="user", parts=[types.Part(text=text)])):
        events.append(event)
    return events, session_id


def tool_calls(events: list) -> list[str]:
    return [fc.name for e in events for fc in (e.get_function_calls() or [])]


def tool_results(events: list) -> dict[str, Any]:
    return {fr.name: fr.response for e in events for fr in (e.get_function_responses() or [])}
