# Architecture: the warranty claim platform from five perspectives

One system, five readers. Each section answers the question that reader asks first and ends with the files to read next.
All names, VINs, part numbers and endpoints are fictitious sample data.

| You are | Your question | Section |
|---|---|---|
| Architect | What runs where, who owns it, and where are the trust boundaries? | [1. Architect](#1-architect-what-runs-where) |
| Engineer | What happens in code when a request arrives? | [2. Engineer](#2-engineer-how-a-request-flows-through-the-code) |
| Prompt developer | What does the model actually see, and which text do I change? | [3. Prompt developer](#3-prompt-developer-what-the-model-sees) |
| Evaluation owner | How do we know a change is safe to ship? | [4. Evaluation loop](#4-evaluation-loop-from-eval-case-to-production-traffic) |
| Business user | What does a service advisor or adjuster experience, and what are the rules? | [5. Business user](#5-business-user-the-claim-journey) |

---

## The system in one picture

There are **two agents a person talks to**, both built with ADK:

- **`warranty_desk`** (app `warranty_claim`, or `oem_na__warranty_claim` when the platform builds it from the
  manifest): a conversational LLM agent that a dealership service advisor uses to file a claim.
- **`claim_flow`**: a deterministic graph `Workflow` that adjudicates a claim. Only its first node calls a model,
  and it pauses for a human adjuster when the rules can't decide.

Around them are **four shared services** they call, and a **platform kit** that wraps every use case with policy,
audit, telemetry, identity and model routing.

```mermaid
flowchart LR
  advisor([Service advisor]) --> desk
  adjuster([Adjuster]) --> flow

  subgraph usecase["Use case: warranty-claim (tenant oem-na)"]
    desk["warranty_desk<br/>LlmAgent"]
    intake["claim_intake<br/>sub-agent, single_turn"]
    explainer["coverage_explainer<br/>AgentTool"]
    estimator["labor_estimator<br/>AgentTool + code executor"]
    flow["claim_flow<br/>graph Workflow"]
    desk --> intake
    desk --> explainer
    desk --> estimator
  end

  subgraph shared["Shared platform services"]
    dms[("DMS<br/>MCP server :8100")]
    labor[("Labor times<br/>REST / OpenAPI :8300")]
    parts["parts_lookup agent<br/>A2A :8200"]
    oem[("OEM claims API<br/>OAuth bearer :8400")]
  end

  desk -- "MCP: get_vehicle, get_service_history, check_coverage" --> dms
  desk -- "OpenAPI tools" --> labor
  desk -- "A2A via AgentTool" --> parts
  desk -. "only if OEM_CLAIMS_OAUTH_* is set" .-> oem
  flow -- "in-process: dms_mcp.data" --> dms

  subgraph kit["platform_kit (wraps every App)"]
    plugins["Plugins: audit, claim ceiling,<br/>PII redaction, retry, global instruction"]
    models["Model routing:<br/>fast / reasoning classes"]
    tel["Telemetry:<br/>OTel to JSONL, OTLP or Cloud Trace"]
  end
  kit -. wraps .-> desk
```

`claim_flow` reads the DMS data module directly (`dms_mcp.data`) instead of going over MCP, because its checks are
deterministic code, not model tool calls.

---

## 1. Architect: what runs where

### Locally

Everything is a Python process on `127.0.0.1`. `mise run services -- final` starts the shared services, and
`--with-claim` adds the manifest-built claim service. `mise run web -- final` runs ADK's dev UI over the
`solution/agents/` folder, which holds four apps: `warranty_claim`, `claim_flow` and their YAML twins.

```mermaid
flowchart TB
  subgraph t1["Terminal 1: mise run services -- final --with-claim"]
    claim["claim service :8000<br/>services.entry claim<br/>manifest-built App behind ADK FastAPI"]
    dms["dms :8100 /mcp"]
    parts["parts :8200 (A2A)"]
    labor["labor :8300"]
    oem["oem :8400"]
  end
  subgraph t2["Terminal 2: mise run web -- final --port 8080"]
    web["adk web<br/>warranty_claim, claim_flow,<br/>warranty_claim_yaml, claim_flow_yaml"]
  end
  web -- "PARTS_AGENT_URL, LABOR_API_URL" --> parts & labor
  web -. "DMS over stdio (subprocess) unless DMS_MCP_URL is set" .-> dmsstdio["dms_mcp.server (child process)"]
  claim --> dms & parts & labor
  files[(".adk/sessions.db (with --session sqlite)<br/>.traces/spans.jsonl")]
  claim --> files
  web --> files
```

Both default to port 8000, so give `adk web` another port (`--port 8080`) when the claim service is running.

### On Google Cloud (`mise run deploy:all`)

One container image runs in five roles (`SERVICE=claim|parts|dms|labor|oem`). The pipeline deploys four of them as
private Cloud Run services; the OEM mock is local only.

```mermaid
flowchart LR
  user([Caller with run.invoker]) -- "ID token<br/>(gcloud run services proxy)" --> claim

  subgraph run["Cloud Run, region from manifest (us-central1), all --no-allow-unauthenticated"]
    claim["claim-oem-na-warranty-claim<br/>SA: claim-oem-na-warranty-claim<br/>revisions: stable + tag 'canary'"]
    dms["dms-oem-na-warranty-claim"]
    labor["labor-oem-na-warranty-claim"]
    parts["parts-oem-na-warranty-claim"]
  end

  claim -- "MCP + ID token<br/>X-Tenant-Id, X-Use-Case, X-Session-Id" --> dms
  claim -- "REST + ID token" --> labor
  claim -- "A2A + ID token" --> parts

  subgraph gcp["Managed services"]
    gemini["Gemini on Agent Platform (Vertex)"]
    runtime["Agent Runtime instance<br/>(sessions, plus Memory Bank if the manifest asks)"]
    gcs[("GCS: ...-artifacts (versioned)<br/>...-evals")]
    ar[("Artifact Registry: agents/platform:TAG")]
    obs["Cloud Trace / Logging / Monitoring"]
  end

  claim --> gemini
  parts --> gemini
  claim -- "SESSION_SERVICE_URI=agentengine://..." --> runtime
  claim -- "ARTIFACT_SERVICE_URI=gs://..." --> gcs
  claim & parts & dms & labor -- "TRACE_TO_CLOUD=1" --> obs
  ar -. image .-> run
```

### Ownership and trust boundaries

| Layer | Owner | Lives in | Can the use-case team change it? |
|---|---|---|---|
| Agent definition (instructions, sub-agents, callbacks) | Use case | `usecases/warranty-claim/agents/*.yaml`, `agents/warranty_claim/` | Yes |
| Manifest (tools by catalog ref, models by class, guardrails, eval gate) | Use case, validated by platform | `usecases/warranty-claim/manifest.yaml` | Yes, within the schema in `platform_kit/manifest.py` |
| Tool endpoints and credentials | Platform | `platform_kit/catalog.yaml` + env vars | No: the manifest names `catalog://` refs, never URLs |
| Plugins (audit, policy, PII), telemetry, identity | Platform | `platform_kit/` | No: plugins run before the agent's own callbacks and can veto them |
| Model choice | Platform | `MODEL_FAST`, `MODEL_REASONING`, `MODEL_FALLBACK` | Only the class (`fast` / `reasoning`) |
| Infra (service accounts, buckets, registry, IAM) | Platform | `deploy/terraform/` | No |

Boundaries worth calling out:

- **Every service has its own service account.** The claim SA gets `roles/run.invoker` on exactly the three
  services it calls, plus `roles/aiplatform.user`. Nothing is public.
- **Tenant identity travels with every outbound call**: `X-Tenant-Id` / `X-Use-Case` / `X-Session-Id` headers on
  MCP and REST (`platform_kit/catalog.py`), and A2A request metadata for the parts agent.
- **Prompts and tool payloads stay out of traces** by default (`ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=false`); the
  audit log stores a SHA-256 digest of each tool result, not the result itself.
- **Sessions are scoped by app name**, so the platform names the app `<tenant>__<use case>` (`oem_na__warranty_claim`).

Read next: [deploy.md](deploy.md), `platform_kit/manifest.py`, `deploy/terraform/main.tf`.

---

## 2. Engineer: how a request flows through the code

### Request path for one advisor turn (claim service)

```mermaid
sequenceDiagram
  autonumber
  participant C as Client
  participant F as ADK FastAPI<br/>(get_fast_api_app)
  participant R as Runner
  participant P as Plugins<br/>(audit → policy → PII → retry → global instr.)
  participant D as warranty_desk
  participant M as Gemini
  participant T as Tools (MCP / OpenAPI / A2A / AgentTool)
  participant S as Session + artifact services

  C->>F: POST /run {app_name, user_id, session_id, new_message}
  F->>R: run_async
  R->>S: load session (state, events)
  R->>D: invoke_agent (before_agent_callback: seed_state)
  loop until the model answers with text
    D->>P: before_model_callback (PII redaction rewrites the request)
    D->>M: generate_content (instruction + history + tool declarations)
    M-->>D: function calls
    D->>P: before_tool_callback (audit record, claim ceiling check)
    D->>D: validate_vin (agent's own before_tool_callback)
    D->>T: execute_tool
    T-->>D: result (audit: tool_result with SHA-256)
  end
  D->>D: after_agent_callback: remember_claims → memory
  R->>S: append events, apply state deltas, save artifacts
  F-->>C: list of events
```

### Module map

| Concern | File | Notes |
|---|---|---|
| Desk agent tree | `agents/warranty_claim/agent.py` | `build_app(settings)` is the factory; the module exports only `app` and `root_agent` |
| Settings | `agents/warranty_claim/config.py` | `pydantic-settings`; env vars such as `WARRANTY_MODEL`, `CONFIRM_ABOVE_USD`, `DMS_MCP_URL` |
| Tools | `agents/warranty_claim/tools.py` | MCP toolset (stdio or HTTP), OpenAPI toolset, `submit_claim` with `require_confirmation` |
| A2A client | `agents/warranty_claim/remote.py` | `RemoteA2aAgent` wrapped in `AgentTool` so the desk keeps control |
| Tenant callbacks | `agents/warranty_claim/callbacks.py` | `seed_state`, `remember_claims`, `validate_vin` |
| Adjudication graph | `agents/claim_flow/agent.py` | `parse → enrich → (coverage ‖ fraud) → join → decide → approve / deny / adjuster_review` |
| Manifest → App | `platform_kit/manifest.py` | Loads ADK YAML, sets models by class, injects catalog tools and A2A agents, attaches plugins |
| Plugins | `platform_kit/plugins.py`, `policies.py` | `default_plugins()` for the Python desk; `plugins_for(manifest)` for manifest-built apps |
| Telemetry | `platform_kit/telemetry.py` | Call `init_telemetry()` before building the app |
| One image, five roles | `services/entry.py`, `Dockerfile` | `SERVICE=claim` serves the manifest-built app with `get_fast_api_app` |

### Callback and plugin order

Plugins run first, in registration order. A plugin that returns a value **skips** the rest, including the agent's
own callbacks and the tool's confirmation step. That's how the claim ceiling can block a $6,200 claim before the
advisor is ever asked to confirm it.

```mermaid
flowchart LR
  call["model asks for submit_claim"] --> audit["AuditPlugin<br/>logs tool_call"]
  audit --> ceiling{"ClaimPolicyPlugin<br/>amount > ceiling?"}
  ceiling -- yes --> blocked["result: Policy error, blocked: true<br/>(tool never runs)"]
  ceiling -- no --> vin{"validate_vin<br/>(agent callback)"}
  vin -- bad VIN --> err["result: not a valid VIN"]
  vin -- ok --> confirm{"require_confirmation<br/>amount > CONFIRM_ABOVE_USD?"}
  confirm -- yes --> pause["adk_request_confirmation<br/>(run pauses)"]
  confirm -- no --> run["submit_claim runs<br/>state + artifact written"]
  pause -- "approved" --> run
```

### State keys

| Key | Scope | Written by | Read by |
|---|---|---|---|
| `user:dealer_id` | user (all sessions of this user) | `seed_state` (`DEALER_ID`, default `D-1001`) | instruction template, `submit_claim` |
| `app:labor_rate_usd` | app (every user) | `seed_state` (`LABOR_RATE_USD`, default 165) | instruction template |
| `claim_draft` | session | `claim_intake` (`output_key`) | instruction template `{claim_draft?}` |
| `user:claim_count` | user | `submit_claim` | `submit_claim` (claim id sequence) |
| `last_claim_id`, `memory_saved_for` | session | `submit_claim`, `remember_claims` | `remember_claims` |
| `claim`, `coverage`, `fraud` | session (`claim_flow`) | `enrich`, `decide` | node functions by parameter name |

Read next: [run-locally.md](run-locally.md), [observability.md](observability.md), [TIPS.md](../TIPS.md).

---

## 3. Prompt developer: what the model sees

The desk's prompt isn't one string. ADK assembles it on every model call from several owners' pieces, and a plugin
rewrites it last.

```mermaid
flowchart TB
  g["GlobalInstructionPlugin (platform)<br/>'regulated warranty process… never invent VINs, prices, approvals'"]
  i["Root instruction (use case)<br/>INSTRUCTION_PARTS in agent.py, or root_agent.yaml<br/>with {claim_draft?}, {user:dealer_id?}, {app:labor_rate_usd?} filled from state"]
  td["Tool declarations<br/>MCP tool docstrings (dms_mcp/server.py)<br/>OpenAPI operation summaries (labor_api/openapi.yaml)<br/>function docstrings (submit_claim)<br/>AgentTool = sub-agent description"]
  sa["Sub-agent descriptions<br/>(claim_intake is single_turn: the model calls it like a tool)"]
  h["Conversation history<br/>(compacted every 5 invocations, overlap 1)"]
  mem["preload_memory<br/>past sessions for this user"]
  g & i & td & sa & h & mem --> req["LlmRequest"]
  req --> pii["PiiRedactionPlugin<br/>emails and phone numbers → [redacted]"]
  pii --> model["Gemini (fast or reasoning class)"]
```

Levers, from cheapest to most expensive:

| You want | Change | Where |
|---|---|---|
| The desk to behave differently | One line of the instruction | `INSTRUCTION_PARTS` in `agents/warranty_claim/agent.py` (Python) or `usecases/warranty-claim/agents/root_agent.yaml` (manifest) |
| The model to pick the right tool | The tool's **description** | MCP tool docstrings, OpenAPI `summary` / `description`, Python docstrings |
| Structured extraction | The schema's field descriptions | `agents/warranty_claim/schemas.py` (`ClaimDraft`) |
| A sub-agent to answer differently | Its own instruction | `coverage_explainer`, `labor_estimator`, `claim_intake` |
| A rule the model must never break | Don't prompt it: enforce it | A callback (`validate_vin`) or a platform plugin (`ClaimPolicyPlugin`) |

Behaviours seen in real runs (gemini-3.5-flash, 2026-12-13) that are worth a prompt or eval change:

- **The model "repairs" identifiers.** Given `SAMPLEO0000000001` (letter O), `validate_vin` rejected it, and the
  model then retried with `SAMPLE00000000001` and answered for that vehicle, telling the advisor it had corrected the
  VIN. If you'd rather it asked first, say so in the instruction and add an eval case for it.
- **It can describe actions it didn't take.** After the ceiling plugin blocked a $6,200 claim, the desk told the
  advisor it had "initiated the process" and the claim was "pending adjuster review". No tool did that. Ground
  this by adding an explicit escalation tool, or an instruction plus an eval case that checks the wording.
- **Component vocabulary matters.** `claim_intake` extracted `component: "TCM"`, `check_coverage` replied
  "not a covered component", and the desk recovered by retrying with `transmission`. That cost two extra model
  calls. The coverage tool's docstring, or the schema's `component` description, can list the accepted values.
- **PII redaction is on the request, not the session.** Events and state keep what the advisor typed; only the
  model sees `[redacted]`. Ask the desk to repeat an e-mail address back and it replies `[redacted]`.

Iterate in the dev UI (`mise run web -- final`): edit the instruction, reload, replay the same prompt, and compare
the **Events** tab. Then lock the behaviour in with an eval case (next section).

Read next: [observability.md](observability.md#events-what-the-agent-did-turn-by-turn), `agents/warranty_claim/evals/`.

---

## 4. Evaluation loop: from eval case to production traffic

```mermaid
flowchart LR
  subgraph dev["Develop"]
    change["Change prompt, tool or model"] --> offline["mise run test -- final<br/>scripted model, no network<br/>(plumbing, guardrails, routing)"]
    offline --> evalrun["mise run eval -- final<br/>real model, adk eval"]
  end
  subgraph gate["Promotion gate"]
    evalrun --> metrics{"tool_trajectory_avg_score = 1.0 (IN_ORDER)<br/>final_response_match_v2 ≥ 0.6 (LLM judge)<br/>user-simulator scenario passes"}
    metrics -- fail --> change
    metrics -- pass --> canary["deploy:release<br/>new revision, tag canary, 0% traffic"]
    canary --> g2["deploy:gate<br/>same evals on the manifest-built app<br/>(num_runs 3)"]
    g2 -- fail --> change
    g2 -- pass --> promote["deploy:promote<br/>canary gets 10% (manifest flight.percent)"]
    promote --> full["deploy:promote -- --percent 100"]
  end
  subgraph prod["Observe"]
    full --> traces["Cloud Trace + audit log"]
    traces --> newcase["Bad conversation → new eval case"]
    newcase --> change
  end
```

What each layer catches:

| Layer | Command | Needs a model | Catches | Misses |
|---|---|---|---|---|
| Offline tests | `mise run test -- final` | No | Wiring, plugin order, guardrails, graph routing, HITL pause and resume, manifest compile | Anything about model behaviour |
| Eval set (Python desk) | `mise run eval -- final` | Yes | Wrong or missing tool calls, wrong order, unsupported answers | Rare failures: raise `--num-runs` |
| Eval gate (manifest app) | `mise run deploy:gate` | Yes | The same, on exactly the bundle being shipped | Production-only issues (latency, real data) |
| Canary | `deploy:release` + `deploy:promote` | n/a | Regressions under real traffic, at 10% | Problems no one looks for: watch traces |

The eval set lives in `agents/warranty_claim/evals/core.evalset.json` (and a copy in the use-case bundle):

| Case | Expects tool calls (in order) | Expects the answer to say |
|---|---|---|
| `happy_path_transmission` | `get_vehicle`, `check_coverage`, `submit_claim` | Covered under powertrain-5y-60k; submitted for $1,109 with TR-210 |
| `uncovered_component_not_submitted` | `get_vehicle`, `check_coverage` (and **no** `submit_claim`) | Outside powertrain limits; can't submit |
| `parts_lookup_for_dtc` | `parts_lookup` | CAT-2210, $1,395.50, 3 on hand |
| `simulated_impatient_advisor` | (LLM user simulator, up to 8 turns) | Gives mileage only when asked; accepts TR-210; confirms |

`IN_ORDER` means the expected calls must appear in that order, and extra calls in between are allowed. So the desk
may also call `get_service_history` or `parts_lookup` without failing the case.

The happy path asks for $1,109, which is above `CONFIRM_ABOVE_USD` (1,000), so `submit_claim` pauses for
confirmation. Keep that in mind when you read a failed trajectory.

Read next: [tasks.md](tasks.md#eval), the `google-agents-cli-eval` skill in `.claude/skills/`.

---

## 5. Business user: the claim journey

### A service advisor files a claim (warranty desk)

```mermaid
sequenceDiagram
  actor A as Service advisor
  participant D as Warranty desk
  participant Sys as Dealer systems + OEM catalog
  A->>D: "File a claim: VIN …, 42,000 mi, harsh shift, P0730, TCM, TR-210, $1,109"
  D->>Sys: Look up vehicle, history, coverage, labor time, part and stock
  D-->>A: Summary: covered (powertrain 5y/60k), part TCM-4471 ($812, 2 days away). Confirm?
  A->>D: "Yes, submit it."
  D-->>A: Over $1,000: approve this submission? (confirmation step)
  A->>D: Approve
  D-->>A: Claim WC-D-1001-0001 submitted. Saved as claim-WC-D-1001-0001.json
```

### The rules, in business terms

| Situation | What happens | Configured by |
|---|---|---|
| Vehicle outside its plan's years or miles | The desk explains why and does **not** submit | DMS coverage plans (`dms_mcp/data.py`) |
| Component not on any plan | Not covered | Same |
| Claim total over **$1,000** | The advisor must explicitly approve the submission | `CONFIRM_ABOVE_USD` |
| Claim total over **$5,000** | Blocked: needs an adjuster; never sent straight to the OEM | `claim_ceiling_usd` in the manifest, or `CLAIM_CEILING_USD` |
| Invalid VIN (not 17 characters, or contains I, O or Q) | Rejected before any lookup | `validate_vin` |
| E-mail addresses and phone numbers in the chat | Hidden from the AI model | PII redaction guardrail |
| Every lookup and submission | Recorded in an audit log with who, when, which session | Audit plugin (always on) |

Coverage plans in the sample data (illustrative only):

| Plan | Components | Limit |
|---|---|---|
| Powertrain | engine, transmission, drive axle | 5 years / 60,000 mi |
| Basic | infotainment, electrical, HVAC, suspension | 3 years / 36,000 mi |
| Emissions | catalytic converter, oxygen sensor | 8 years / 80,000 mi |

### An adjuster's queue (claim_flow)

```mermaid
flowchart LR
  claim["Claim arrives"] --> cov{"Covered?"}
  cov -- no --> deny["DENIED<br/>with the reason"]
  cov -- yes --> risk{"Fraud signals score < 0.5<br/>AND mileage ≤ 50,000?"}
  risk -- yes --> approve["APPROVED automatically"]
  risk -- no --> human["Adjuster review<br/>(workflow waits)"]
  human -- "approve" --> approve
  human -- "reject" --> deny
```

Fraud signals (each adds 0.4 to the score): odometer below the DMS record by more than 1,000 mi, unknown VIN, or no
repair order on file. A review can wait as long as needed: the workflow is resumable, so the pause survives a
restart when sessions are persistent.

Read next: [run-locally.md](run-locally.md#script-a-the-warranty-desk) to try these journeys yourself.
