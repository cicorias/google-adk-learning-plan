# Bells and switches: every knob in the final solution

There are three places to configure the solution, each with a different owner:

| Place | Owner | Affects | Changed by |
|---|---|---|---|
| **`.env` / environment variables** | Whoever runs it | Local runs; Cloud Run env (set by `deploy:release`) | Editing `.env`; real env vars win over `.env` |
| **`usecases/warranty-claim/manifest.yaml`** | Use-case team | The manifest-built app (claim service, deploy, gate) | A PR to the bundle; `deploy:validate` checks it |
| **Code-level constants** | Use-case or platform engineers | Everything built from that code | Edit `source/`, then `mise run labs:generate` |

The Python desk (`agents/warranty_claim`, what `adk web` shows) reads `.env` through `Settings` and
`default_plugins()`. The manifest-built app (`oem_na__warranty_claim`, the claim service) takes its policy from the
manifest instead. Where the two differ, the table says so.

---

## Environment variables

### Model access (pick one)

| Variable | Default | Effect |
|---|---|---|
| `GOOGLE_API_KEY` | empty | Gemini API (AI Studio). **If set, it wins over Vertex.** |
| `GOOGLE_GENAI_USE_ENTERPRISE` | unset | `true` = Gemini on Agent Platform (Vertex) with ADC. Replaces the deprecated `GOOGLE_GENAI_USE_VERTEXAI` |
| `GOOGLE_CLOUD_PROJECT` | empty | Project for Vertex, deploys and the eval gate |
| `GOOGLE_CLOUD_LOCATION` | `global` | Vertex location; try `global` if a model isn't found in a region |

### Models and routing

Use cases ask for a model *class*; the platform maps classes to models (`platform_kit/models.py`).

| Variable | Default | Effect |
|---|---|---|
| `WARRANTY_MODEL` | `gemini-3.5-flash` | The desk's model when no platform override is set (`Settings.model`) |
| `MODEL_FAST` | `WARRANTY_MODEL` | The `fast` class. **Overrides the use case's own choice** for every tenant |
| `MODEL_REASONING` | same as fast | The `reasoning` class (used by `coverage_explainer`). `claude-sonnet-4-6` = Claude on Vertex (no key); `litellm:anthropic/claude-sonnet-4-6` = via LiteLLM (needs `ANTHROPIC_API_KEY`); `apigee/...` = through an Apigee gateway |
| `MODEL_FALLBACK` | empty | Comma-separated fallbacks; wraps the choice in `FallbackModel` (fails over on 429/5xx only) |
| `PARTS_MODEL` | `WARRANTY_MODEL` | The shared parts agent's model; the slowest hop in traces, so a good first knob for latency |
| `ANTHROPIC_API_KEY` | empty | Only for `litellm:` Claude |

### Model resilience: 429s and overload (`platform_kit/resilience.py`)

Without these, the Gen AI SDK makes **one** attempt, and a single `429 RESOURCE_EXHAUSTED` fails the turn. The
platform plugin `ModelResiliencePlugin` (desk and manifest app) and the parts agent's own callbacks apply them to
every model request. Why and how to read the errors: [evaluation.md § 9](evaluation.md#9-429-resource_exhausted-where-it-comes-from-and-what-to-do).

| Variable | Default | Effect |
|---|---|---|
| `MODEL_RETRY_ATTEMPTS` | `5` | Attempts per model call, including the first, on 408/429/500/502/503/504. `1` disables retries |
| `MODEL_RETRY_INITIAL_DELAY` | `2.0` | Seconds before the first retry; doubles each time, with up to 1 s of jitter |
| `MODEL_RETRY_MAX_DELAY` | `30.0` | Cap on one wait. With the defaults a call gives up after about 30 s of waiting |
| `VERTEX_SHARED_REQUEST_TYPE` | empty | `priority` sends `X-Vertex-AI-LLM-Shared-Request-Type: priority` (Priority PayGo, billed at a higher rate; Vertex AI only) |
| `GOOGLE_CLOUD_LOCATION` | `global` | Keep `global`: Vertex routes each request to a region with capacity, the cheapest 429 fix |
| `MODEL_FALLBACK` | empty | After the retries, fail over to another model (above) |

### Use-case behaviour

| Variable | Default | Effect | Applies to |
|---|---|---|---|
| `TENANT_ID` | `oem-na` | Tenant in audit records, span resource attributes, A2A metadata | both |
| `DEALER_ID` | `D-1001` | Seeded into `user:dealer_id` on a new user's first turn; part of claim ids | both |
| `LABOR_RATE_USD` | `165` | Seeded into `app:labor_rate_usd` | both |
| `CONFIRM_ABOVE_USD` | `1000` | `submit_claim` asks the user to approve above this amount | both (via `Settings`) |
| `CLAIM_CEILING_USD` | `5000` | `ClaimPolicyPlugin` blocks submissions above this | **Python desk only**; the manifest app uses `policies.claim_ceiling_usd` |
| `ADK_MAX_LLM_CALLS` | 500 (ADK) | Hard cap on model calls per invocation | both; the manifest sets it from `policies.max_llm_calls` (25) unless already set |

### Service endpoints

| Variable | Default | Effect |
|---|---|---|
| `DMS_MCP_URL` | empty | Empty: the desk spawns the DMS MCP server as a **stdio** subprocess. Set (`http://127.0.0.1:8100/mcp`): Streamable HTTP, sending an ID token when one is available |
| `LABOR_API_URL` | `http://127.0.0.1:8300` | Base URL substituted into the labor OpenAPI spec |
| `PARTS_AGENT_URL` | `http://127.0.0.1:8200` | Where the parts agent's A2A card is fetched (`/.well-known/agent-card.json`) |
| `PARTS_MAX_TOOL_CALLS` | `6` | Parts agent: tool calls allowed per A2A request before tools return "limit reached" (stops guessing loops) |
| `PARTS_TIMEOUT_S` | `120` | httpx timeout for the desk's A2A calls (ADK's default is 600 s). It limits how long the stream may go **silent**, not the call's total length: a remote that keeps sending events can run longer |
| `OEM_CLAIMS_URL` | `http://127.0.0.1:8400` | The OEM claims API (only used with OAuth below) |
| `PUBLIC_HOST`, `PUBLIC_PORT`, `PUBLIC_PROTOCOL` | `127.0.0.1`, `8200`, `http` | What the parts agent writes into its own A2A card (set by `deploy:release` on Cloud Run) |

### User-delegated OAuth (lesson 7)

Set `OEM_CLAIMS_OAUTH_CLIENT_ID` and the desk **replaces** `submit_claim` with the OEM claims API, called as the
signed-in user (3-legged OAuth: the run pauses with an `adk_request_credential` request, and the client
completes the consent flow and sends the result back).

| Variable | Effect |
|---|---|
| `OEM_CLAIMS_OAUTH_CLIENT_ID` / `_CLIENT_SECRET` | Turns the switch on |
| `OEM_CLAIMS_ENTRA_TENANT` | Use Microsoft Entra endpoints for this tenant… |
| `OEM_CLAIMS_AUTHORIZE_URL` / `_TOKEN_URL` | …or any other OAuth2 authorization server |
| `OEM_CLAIMS_SCOPES` | Space-separated scopes (default `openid offline_access`) |

### Telemetry

| Variable | Default | Effect |
|---|---|---|
| `TRACE_FILE` | `.traces/spans.jsonl` | Local span file (relative to the repo root for `mise run services`) |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | empty | Send spans over OTLP/HTTP instead (Jaeger, Phoenix, a collector…). Wins over everything else |
| `TRACE_TO_CLOUD` | empty | `1` = Cloud Trace, Logging and Monitoring (set on Cloud Run) |
| `OTEL_SERVICE_NAME` | per service | `service.name` on spans |
| `FLIGHT` | `local` | `deployment.flight` on spans: `stable` / `canary` in the cloud |
| `ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS` | `false` here (ADK's default is `true`) | Put prompts and tool payloads in spans. Keep it off anywhere real data flows |
| `ADK_TELEMETRY_IGNORE_RUN_CONFIG` | unset | `1` = per-request settings can't turn content capture back on (forced by `content_capture: none`) |

### Safety add-ons

| Variable | Effect |
|---|---|
| `MODEL_ARMOR_PROMPT_TEMPLATE` | Adds Google Model Armor screening of prompts, responses and tool outputs (`projects/…/templates/…`). Python desk: on whenever set. Manifest app: also needs `model_armor` in `policies.guardrails` |
| `MODEL_ARMOR_RESPONSE_TEMPLATE`, `MODEL_ARMOR_TOOL_TEMPLATE` | Separate templates for responses and tool output (Python desk) |

### Claim service and deploy

| Variable | Effect |
|---|---|
| `MANIFEST` | Path of the manifest the claim service builds (default: the warranty-claim bundle) |
| `SESSION_SERVICE_URI` | `agentengine://…` (Agent Runtime), `sqlite:///…`, or unset for in-memory. `deploy:runtime` reuses it instead of creating a runtime |
| `MEMORY_SERVICE_URI` | `agentengine://…` for Memory Bank (set when the manifest says `memory: memory-bank`) |
| `ARTIFACT_SERVICE_URI` | `gs://bucket` for claim artifacts |
| `WITH_UI` | `1` = serve the ADK dev UI from the claim service too |
| `ALLOW_ORIGINS` | Comma-separated CORS origins |
| `TREE` | `final` (default) or `capstone`: which tree the deploy tasks ship |
| `ADK_EVAL_STORAGE_URI` | Default `--storage` for `mise run eval` |
| `EVAL_PARALLELISM` | Default `--parallelism` for `mise run eval` (2; ADK's own default is 4) |
| `EVAL_JUDGE_MODEL`, `EVAL_SIMULATOR_MODEL` | Replace the judge / user-simulator models in `test_config.json` for one run |
| `EVAL_CONFIRM_ABOVE_USD` | Confirmation threshold during evals (default 1e9: `adk eval` can't answer the pause) |
| `AGENTS_CLI_AGENT` | Default coding agent for `mise run setup` skills |
| `AGENTS_CLI_TELEMETRY` | `0` opts out of agents-cli usage telemetry |

---

## Manifest switches (`usecases/warranty-claim/manifest.yaml`)

Schema: `platform_kit/manifest.py` (unknown keys are rejected). Validate with `mise run deploy:validate`.

| Field | Values | Effect |
|---|---|---|
| `metadata.tenant`, `.name` | lowercase ids | App name `oem_na__warranty_claim`; Cloud Run and SA names `<svc>-oem-na-warranty-claim` |
| `runtime.target` | `cloud-run` \| `agent-runtime` \| `gke` | Declared target (the pipeline implements Cloud Run) |
| `runtime.region` | e.g. `us-central1` | Region for every deploy task |
| `runtime.scaling` | `min`, `max`, `concurrency` | Cloud Run scaling (`min` applies to claim only) |
| `runtime.flight` | `tag`, `percent` | Canary tag name and the default `deploy:promote` percentage |
| `models.default` | `fast` \| `reasoning` | Class for every agent in the bundle |
| `models.overrides` | `{agent_name: class}` | Per-agent class (`coverage_explainer: reasoning`) |
| `agents.root` | path | The ADK YAML root agent: no platform tools in it |
| `tools[]` | `{name, type: mcp\|openapi, ref: catalog://…, filter}` | Platform-resolved toolsets; `filter` limits the tools exposed |
| `a2a[]` | `{name, ref: catalog://a2a/…, mode: tool\|sub_agent}` | Remote agents: `tool` keeps the desk in control; `sub_agent` lets the model hand off |
| `state.sessions` | `durable` \| `ephemeral` | `durable` makes `deploy:runtime` create an Agent Runtime for sessions |
| `state.memory` | `in-memory` \| `memory-bank` | `memory-bank` also points the memory service at the runtime |
| `state.artifacts` | `gcs` \| `in-memory` | Declared; the pipeline always sets the GCS bucket |
| `policies.guardrails` | `claim_ceiling`, `pii_redaction`, `tool_call_retry`, `model_armor`, `tool_call_integrity` | Which plugins wrap the app. `AuditPlugin` and the global instruction are always on |
| `policies.claim_ceiling_usd` | number | Ceiling for `claim_ceiling` |
| `policies.audit` | `full` | Fixed: audit isn't optional |
| `policies.content_capture` | `none` \| `events` | `none` forces prompt content out of spans |
| `policies.max_llm_calls` | 1–500 | Becomes `ADK_MAX_LLM_CALLS` |
| `eval.sets`, `eval.config` | paths | Gate inputs |
| `eval.num_runs` | 1–20 | Gate repetitions |
| `eval.gate` | `required` | Fixed: every use case must pass |

## Platform catalog (`platform_kit/catalog.yaml`)

Maps `catalog://` refs to endpoints. Use cases can't see or change URLs; the platform sets them per environment
through the `url_env` variables (`DMS_MCP_URL`, `LABOR_API_URL`, `PARTS_AGENT_URL`). Add a shared service here, then
a use case can reference it.

## Code-level constants

Change these in `source/` and regenerate.

| Constant | Where | Value |
|---|---|---|
| Auto-approve mileage limit | `agents/claim_flow/agent.py` `AUTO_APPROVE_MAX_MILES` | 50,000 |
| Fraud score threshold / weight | `claim_flow/agent.py` `decide`, `fraud_signals` | < 0.5 auto; 0.4 per flag |
| Event compaction | `agents/warranty_claim/agent.py` `EventsCompactionConfig` | every 5 invocations, overlap 1 |
| Tool retries | `ReflectAndRetryToolPlugin(max_retries=2)` | 2 |
| Global instruction text | `platform_kit/plugins.py`, `policies.py` | "regulated warranty process…" |
| PII patterns | `PiiRedactionPlugin.PATTERNS` | e-mail; phone numbers (not digit runs inside words such as VINs) |
| Coverage plans and sample vehicles | `dms_mcp/data.py` | fictitious |
| Parts and stock | `parts_agent/agent.py` | fictitious |
| Labor operations | `labor_api/app.py` | fictitious |

## Run-time flags (tasks)

| Flag | On | Effect |
|---|---|---|
| `--session sqlite` | `web`, `chat`, `api` | Sessions persist in `.adk/sessions.db` (a paused adjuster review survives a restart) |
| `--start` | most tasks | Use a lesson's start tree |
| `--port N` | `web`, `api` | Default 8000 |
| `--with-claim`, `--dms-stdio` | `services` | Add the claim service; skip DMS over HTTP |
| `--num-runs N`, `--manifest`, `--storage` | `eval` | See [tasks.md](tasks.md#eval) |
| `--brief`, `--list`, `--trace`, `--all`, `--clear` | `traces` | See [tasks.md](tasks.md#traces) |
| `--percent N` | `deploy:promote` | Traffic to the canary |
| `--purge-buckets`, `--yes` | `deploy:destroy` | See [deploy.md](deploy.md#5-tear-down) |
