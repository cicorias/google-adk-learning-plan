# @file 2
"""For comparison only: roughly the same pipeline with the deprecated workflow agents.

SequentialAgent / ParallelAgent / LoopAgent still run in ADK 2.x but emit DeprecationWarning, can only
compose agents (not plain functions), and have no routing; prefer `Workflow` (agent.py). Not an app.
"""
from __future__ import annotations

import warnings

from google.adk import Agent

with warnings.catch_warnings():
    warnings.simplefilter("ignore", DeprecationWarning)
    from google.adk.agents import ParallelAgent, SequentialAgent

from warranty_claim.config import Settings


def build_legacy_pipeline(settings: Settings | None = None) -> SequentialAgent:
    model = (settings or Settings()).model
    parse = Agent(name="legacy_parse", model=model, instruction="Extract claim fields.", output_key="draft")
    coverage = Agent(name="legacy_coverage", model=model, instruction="Assess coverage for {draft}.",
                     output_key="coverage")
    fraud = Agent(name="legacy_fraud", model=model, instruction="List fraud signals for {draft}.",
                  output_key="fraud")
    decide = Agent(name="legacy_decide", model=model,
                   instruction="Given {coverage} and {fraud}, say APPROVE, DENY or REVIEW with one reason.")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        checks = ParallelAgent(name="legacy_checks", sub_agents=[coverage, fraud])
        return SequentialAgent(name="legacy_claim_pipeline", sub_agents=[parse, checks, decide])
