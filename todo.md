# TODO: agents-cli idioms not yet used in this workspace

Found by checking every idiom in the agents-cli skills (`google-agents-cli-adk-code`, `-eval`, `-observability`,
`-deploy` and the recipe index) and in an `agents-cli create --agent adk_python` scaffold against `source/`.
Every ADK API named here exists in the installed google-adk 2.16.1. (2026-12-18)

Remember: edit `source/`, never `labs/` or `solution/`, and run `mise run ci` after each batch. Items that touch a
lesson's code need `@lab` markers and a test in `source/tests/test_dayNN_*.py`.

**Size:** S = under an hour, one or two files · M = half a day, a lesson's code and tests · L = a new lesson or
lesson section.

## Batch A: cost levers (do together, then measure with one eval run)

Items 1–3 all change what the model is sent or bills for, so change them together and compare `mise run eval`
results (scores, tokens and latency) before and after. Keep each one only if quality holds.

- [ ] **1. Move the fixed rules into `static_instruction`** · S · rank 1
  - Where: `source/agents/warranty_claim/agent.py:28-40` (`INSTRUCTION_PARTS`).
  - Why: the instruction puts `{claim_draft?}`, `{user:dealer_id?}` and `{app:labor_rate_usd?}` near the top. Gemini
    discounts only a repeated prompt *prefix*, and `claim_draft` changes every turn, so the long fixed rules after it
    are never cached.
  - Do: put the fixed rules in `static_instruction` (sent word for word as the system instruction), and keep only the
    `{key?}` parts in `instruction` (ADK then sends it as a user turn before the latest message).
  - Check: the offline tests still pass. The scripted model doesn't read the prompt, so also run an eval.

- [ ] **2. Use a cheaper summarizer and a token trigger for compaction** · S · rank 2
  - Where: `source/agents/warranty_claim/agent.py:189`, `EventsCompactionConfig(compaction_interval=5, overlap_size=1)`.
  - Why: each summary calls the root agent's model. A turn count also misses one huge pasted repair order.
  - Do: `EventsCompactionConfig(token_threshold=..., event_retention_size=..., summarizer=LlmEventSummarizer(llm=...))`
    with a flash-lite model, read through `Settings` (not `os.getenv`). `LlmEventSummarizer` is in
    `google.adk.apps.llm_event_summarizer`.
  - Check: whether a lesson's text teaches `compaction_interval` by name. If it does, update the lesson and keep
    both forms in the explanation.

- [ ] **3. Set `thinking_level`** · S · rank 4
  - Where: the agents' `generate_content_config` (`types.ThinkingConfig(thinking_level=...)`), with the level in
    `Settings`.
  - Why: thinking tokens are billed as output. `claim_intake` (extraction) and `coverage_explainer` probably need
    little thinking.
  - Do: try `low` on the sub-agents first and leave the root at its default. Don't set `thinking_budget` on Gemini 3+
    (deprecated on 3, rejected on 4).
  - Depends on: an eval baseline (Batch A's measurement), since the skill says to measure each cost change before
    keeping it.

## Batch B: observability and eval hygiene (independent of each other; quick wins)

- [ ] **4. Tag traces with the deployed commit (`service.version`)** · S · rank 3
  - Where: `scripts/deploy.py`, the environment of each Cloud Run service (release step).
  - Do: set `OTEL_RESOURCE_ATTRIBUTES=service.version=<git short sha>`, adding to any value already there rather
    than overwriting it.
  - Why: each trace then shows which revision answered. With `deploy:promote` splitting traffic, it's how you tell
    canary traces from stable ones.

- [ ] **5. Loosen the fixed tool order in the eval** · S · rank 5
  - Where: `source/agents/warranty_claim/evals/test_config.json` and
    `source/usecases/warranty-claim/evals/test_config.json` (`tool_trajectory_avg_score`, `IN_ORDER`, threshold 1.0).
  - Why: the eval skill says to grade tool use with rubrics, because a fixed sequence fails when the agent reorders
    calls or adds a harmless lookup. The `rubric_based_tool_use_quality_v1` rubrics (`vehicle_lookup_first`,
    `coverage_before_submit`) already state the real rules.
  - Do: switch to `ANY_ORDER`, or drop the metric and keep the rubrics. Update `source/tests/test_day09_eval.py` and
    the lesson 9 text if they name the match type.

## Batch C: new teaching material (each is its own piece of work; order by course value)

- [ ] **6. Event-driven claims with `trigger_sources`** · L · rank 6
  - Idiom: `get_fast_api_app(trigger_sources=["pubsub", "eventarc"])`, or locally
    `adk api_server --trigger_sources "pubsub,eventarc"`. It adds `/apps/{app}/trigger/pubsub` and
    `/apps/{app}/trigger/eventarc`, decodes the event, creates a session per event, and retries with backoff.
  - Why: a closed repair order in the DMS starting `claim_flow` with no chat is a realistic warranty scenario. The
    `ambient-expense-agent` recipe has the same shape as `claim_flow` (rules in code, an LLM only for high-value
    cases, pause for approval), so it's a ready reference.
  - Scope: a local fake publisher (offline test), the route in `source/services/entry.py`, and optionally a Pub/Sub
    topic and push subscription in Terraform for the capstone.

- [ ] **7. `LongRunningFunctionTool` for OEM adjudication** · M · rank 7
  - Idiom: wrap a function in `LongRunningFunctionTool` (`google.adk.tools.long_running_tool`) when the result
    arrives later. The client sends the final `FunctionResponse` when it's ready.
  - Why: `submit_claim` returns at once. In reality the manufacturer decides days later. The `oem_claims` mock could
    return "pending" and complete later.
  - Pairs with: 6 (the decision could arrive as an event).

- [ ] **8. `RetryConfig`, `timeout` and `parallel_worker` on workflow nodes** · M · rank 8
  - Where: `source/agents/claim_flow/agent.py`.
  - Why: `enrich` reads in-process data today, so there's nothing to retry. The idiom becomes worth teaching once a
    node calls the DMS over the network: node retries are the workflow counterpart of
    `platform_kit/resilience.py`. `node(..., parallel_worker=True)` would suit checking each claim line item.
  - Do: only together with a change that makes a node do network I/O. Otherwise it teaches retries on code that
    can't fail.

- [ ] **9. A store for prompts and responses, with a retention choice** · L · rank 9
  - Idiom: the agents-cli template's Terraform (`deployment/terraform/single-project/telemetry.tf` plus
    `shared/completions.sql`) sends content to a logs bucket and BigQuery, joined in a `completions_view`. The
    observability skill asks who may read transcripts, what personal data must be redacted, and how long to keep
    them (it recommends 30 days) *before* the first deploy.
  - Why: content capture can be configured (`platform_kit/telemetry.py`), but nothing stores or expires the text.
    This fits the capstone's governance material: the PII redaction plugin already exists.
  - Reference: scaffold a throwaway project with
    `agents-cli create demo --agent adk_python --deployment-target cloud_run -y` and adapt its `telemetry.tf`.
    Don't copy the template's serving files.

- [ ] **10. Deployment safety: Agent Identity, an eval gate in CI, staging before prod** · L · rank 10
  - Agent Identity: each Cloud Run service runs as its own `principal://` identity. New agents-cli projects use it by
    default; `source/deploy/terraform/main.tf` uses service accounts. Cloud Run can't turn it off again for a
    service once on, so try it in a throwaway project first.
  - CI eval gate: `.github/workflows/ci.yml` runs only offline tests, and `deploy:gate` runs only locally. Gating
    on evals in CI needs model credentials as a secret (and costs money per run), so make it a manual or nightly job,
    not on every push.
  - Staging then prod with approval: what `agents-cli infra cicd` generates. Lower priority for a course that deploys
    into one sandbox project.
  - Do these three separately; they don't depend on each other.

## Suggested order

1. Batch A (1 + 2, then 3 after the baseline eval), in one branch, with one eval comparison.
2. Batch B (4, 5), in one small branch.
3. Batch C as separate branches, in order 6 → 7 (they build on each other) → 8 → 9 → 10.

## Not worth it here, and why

- **`ManagedAgent`** (Google-hosted agents such as Antigravity): no task in the warranty domain needs server-side
  research or code execution, and it ties the course to a preview API.
- **`SkillToolset`** (runtime-loaded `SKILL.md` folders): the agents have a small, fixed tool set; nothing needs
  rebinding mid-session.
- **`google_search` grounding**: warranty answers must come from DMS and OEM data, not the web. It also disables
  automatic function calling on the agent it sits on.
- **A2UI, Live/voice**: out of scope for a claims desk course; Live also rules out A2A, which the course teaches.
- **`rewind_async`** (roll a session back to before an invocation): niche; resumability and confirmation already
  teach pause and undo-before-commit.
- **Forcing a tool call (`tool_config` mode `ANY` in a `before_model_callback`)**: only needed if evals show the
  model skipping `get_vehicle`, and the `vehicle_lookup_first` rubric already catches that. It also conflicts with
  `output_schema` agents.
- **`.agents-cli-spec.md` design gate** (`google-agents-cli-workflow`): the lesson plan already does the design work.
- **`agents-cli` project commands** (`deploy`, `eval run`, `scaffold enhance`): they expect the one-agent template
  layout (`app/`, `agents-cli-manifest.yaml`); this repo's mise tasks cover the same ground for a multi-agent tree.
- **Context caching (`ContextCacheConfig`)**: it pays only for long static prompts over many turns, and needs a
  4,096-token prefix on Gemini 3. Do item 1 (`static_instruction`) first and measure; revisit only if the prefix
  grows that large.
