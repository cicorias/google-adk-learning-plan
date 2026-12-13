# What to look for: events, state, traces and the audit log

An agent run leaves four kinds of evidence. Each answers a different question:

| Evidence | Answers | Where to find it locally | In the cloud |
|---|---|---|---|
| **Events** | What did the agent decide, turn by turn? | Dev UI **Events** tab; the `/run` response; `GET .../sessions/{id}` | Agent Runtime sessions (`SESSION_SERVICE_URI`) |
| **State and artifacts** | What did it remember or produce? | Dev UI **State** / **Artifacts** tabs; `GET .../sessions/{id}` → `state`; `.../artifacts` | Agent Runtime sessions; the `...-artifacts` bucket |
| **Traces** | Where did the time go, and which service did what? | Dev UI **Trace** tab; `mise run traces` (claim service and shared services) | Cloud Trace (`TRACE_TO_CLOUD=1`) |
| **Audit log** | Who called which tool, with which arguments, when? | stdout of the claim service | Cloud Logging, Cloud Run logs for the claim service |

All four carry the same ids, so you can move between them: `session` (= `gen_ai.conversation.id` in spans),
`invocation` (one user turn), `function_call_id` (one tool call), and `trace_id`.

---

## Events: what the agent did, turn by turn

An event is one step: a model reply, a tool call, a tool result, a state change. Fields worth reading:

| Field | Look for |
|---|---|
| `author` | `warranty_desk`, a sub-agent (`claim_intake`), `user`, or a workflow node path (`claim_flow@1/decide@1`) |
| `content.parts[].functionCall` | The tool the model chose, with its **arguments**. Wrong argument = prompt or tool-description problem |
| `content.parts[].functionResponse` | What the tool returned. `{"error": ...}` here usually comes from a callback or plugin, not the tool |
| `content.parts[].text` | The model's words. Compare them with the tool results: does it claim something no tool returned? |
| `actions.stateDelta` | State written in this step (`claim_draft`, `user:claim_count`, …) |
| `actions.artifactDelta` | Files saved (`claim-WC-….json`) |
| `actions.requestedToolConfirmations` | A tool is waiting for approval (`submit_claim` over $1,000) |
| `actions.route` / `output` (workflows) | Which branch a node took (`AUTO`, `DENY`, `REVIEW`) and what it passed on |
| `invocationId` | Groups every event of one user turn |

### Patterns in a healthy desk turn

The happy path (A1 in [run-locally.md](run-locally.md)) as events, trimmed:

```text
[warranty_desk] STATE    {"user:dealer_id": "D-1001", "app:labor_rate_usd": 165.0}      ← seed_state
[warranty_desk] CALL     claim_intake({"request": "VIN SAMPLE00000000001, 42000 miles, ..."})
[warranty_desk] RESULT   claim_intake -> {"vin": "SAMPLE00000000001", "mileage": 42000, "component": "TCM", ...}
[warranty_desk] STATE    {"claim_draft": {...}}                                         ← output_key
[warranty_desk] CALL     get_vehicle(...)   CALL get_service_history(...)               ← parallel calls
[warranty_desk] CALL     check_coverage({"component": "TCM", ...})
[warranty_desk] RESULT   check_coverage -> {"covered": false, "reason": "component 'tcm' is not a covered component"}
[warranty_desk] CALL     check_coverage({"component": "transmission", ...})            ← self-correction
[warranty_desk] RESULT   check_coverage -> {"covered": true, "plan": "powertrain-5y-60k"}
[warranty_desk] CALL     get_labor_operation({"opcode": "TR-210"})  CALL parts_lookup(...)
[warranty_desk] TEXT     "Before submitting ... please confirm ..."
--- user: "Yes, that's correct. Submit it."
[warranty_desk] CALL     submit_claim({"amount_usd": 1109, ...})
[warranty_desk] CALL     adk_request_confirmation({"originalFunctionCall": {...}})      ← pause
[warranty_desk] CONFIRM? {"call_…": {"hint": "Please approve or reject ...", "confirmed": false}}
--- user: functionResponse adk_request_confirmation {"confirmed": true}
[warranty_desk] RESULT   submit_claim -> {"claim_id": "WC-D-1001-0001", "status": "SUBMITTED"}
[warranty_desk] STATE    {"user:claim_count": 1, "last_claim_id": "WC-D-1001-0001"}
[warranty_desk] STATE    {"memory_saved_for": "WC-D-1001-0001"}                         ← remember_claims
```

### Red flags in events

| You see | It means |
|---|---|
| `submit_claim` without an earlier `check_coverage` in the same session | The instruction isn't being followed: eval case `happy_path_transmission` should fail |
| `submit_claim` result `{"error": "Policy: ...", "blocked": true}` | `ClaimPolicyPlugin` blocked it (amount over the ceiling): working as designed |
| `{"error": "... not a valid 17-character VIN ..."}` | `validate_vin` blocked it before the tool ran |
| The same tool called 3+ times with the same arguments | A retry loop; `ReflectAndRetryToolPlugin` allows 2 retries on errors |
| Arguments like `SAMPLE[redacted]` | The PII regex is matching something it shouldn't |
| Text that names a claim id, price or approval no tool returned | A hallucination: add an eval case |
| No events after a `functionCall` named `adk_request_confirmation` or `adk_request_input` | The run is paused, waiting for you (not hung) |

---

## Traces: where the time went

ADK emits OpenTelemetry spans (schema v2). The platform adds resource attributes (`service.name`, `tenant.id`,
`usecase.id`, `deployment.flight`) and propagates W3C trace context to the DMS (inside the MCP request's `_meta`)
and to the parts agent (HTTP `traceparent`). One advisor turn becomes **one trace across three services**.

### Span names

| Span | Emitted by | Key attributes |
|---|---|---|
| `POST /run` | FastAPI (claim service) | `http.route` |
| `invoke_workflow <agent>` / `invoke_agent <agent>` | ADK | `gen_ai.agent.name`, `gen_ai.conversation.id` (= session id) |
| `generate_content <model>` | ADK | `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens` |
| `execute_tool <tool>` | ADK | `gen_ai.tool.name` |
| `MCP send tools/call <tool>` → `tools/call <tool>` → `dms <tool>` | MCP client → DMS server | joined through `_meta` |
| `GET` (under a labor tool) | httpx instrumentation | `http.status_code` |
| `POST /` (service `parts`) → `invoke_agent parts_lookup` → … | parts agent (A2A) | a whole agent run on the other side |
| `a2a.server.*`, `a2a.client.*`, `… http send/receive` | a2a SDK, ASGI | Plumbing: hundreds per call. `--brief` hides them |

### Reading a local trace

```bash
mise run traces -- --list           # one line per trace; "[no agent]" marks housekeeping traces
mise run traces -- --brief          # the newest trace that ran an agent, without A2A/ASGI plumbing
mise run traces -- --trace 6032d7   # one trace by id prefix
mise run traces -- --clear          # start fresh before an experiment
```

An excerpt from the happy-path turn (`--brief`), 54.8 s in total:

```text
      0.0ms  54806.5ms  POST /run  (warranty-claim)
      6.6ms  54796.3ms        invoke_agent warranty_desk  (warranty-claim)
     29.8ms   1388.9ms          generate_content gemini-3.5-flash   input_tokens=865, output_tokens=217
   1425.6ms   2911.1ms          execute_tool claim_intake
   1429.4ms   2902.6ms                generate_content gemini-3.5-flash   (claim_intake)
   5594.5ms     13.9ms          execute_tool get_vehicle
   5601.4ms      3.9ms              tools/call get_vehicle  (dms)
   8555.9ms     15.1ms          execute_tool search_labor_operations
   8566.5ms      3.3ms            GET  status_code=200
  13232.4ms  36654.7ms          execute_tool parts_lookup
  13245.1ms  36639.7ms                  POST /  (parts)
  13251.2ms  36629.0ms                          invoke_agent parts_lookup  (parts)
  13254.1ms   1302.4ms                            generate_content gemini-3.5-flash  (parts)
  14560.7ms      0.3ms                            execute_tool find_parts  (parts)
  15801.9ms  34075.3ms                            generate_content gemini-3.5-flash  (parts)   ← the bottleneck
```

What to look for:

- **Latency**: sort by duration. Tools (MCP, REST) take milliseconds; model calls take seconds. Here one
  `generate_content` call on the parts agent takes 34 of the 55 seconds. Candidates: a smaller `PARTS_MODEL`, a
  tighter instruction, or calling the parts tools directly instead of via an agent.
- **Number of model calls per turn**: each `generate_content` under `invoke_agent warranty_desk` is one model call.
  Every self-correction (like `TCM` → `transmission`) adds one; a count that grows between releases is a
  regression even when the eval still passes.
- **Token growth**: `input_tokens` rises with every call in a turn (865 → 2,230 above) because the history and tool
  results accumulate. Event compaction (every 5 invocations) bounds this across turns.
- **Errors**: spans with a non-OK status are flagged `[ERROR]`.
- **Cross-service joins**: `dms` and `parts` spans should sit *under* the desk's `execute_tool`. If they appear as
  separate traces, context propagation is broken (see TIPS.md, A2A and MCP sections).
- **Content**: spans hold no prompts or tool payloads unless you set `ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=true`
  locally. The manifest's `content_capture: none` forces it off for the claim service.

### In the dev UI

The **Trace** tab shows the same span tree for the selected event, for the desk running inside `adk web`. It
doesn't include the DMS or parts services' own spans. Use the claim service plus `mise run traces` for the
cross-service view.

### In Google Cloud

With `TRACE_TO_CLOUD=1` (set by `deploy:release`), spans go to Cloud Trace and logs to Cloud Logging through
`telemetry.googleapis.com`.

- **Trace explorer**: filter on `service.name: warranty-claim` and then open a trace; filter on
  `deployment.flight: canary` vs `stable` to compare the canary with production.
- **Per tenant**: `tenant.id` and `usecase.id` are resource attributes on every span.

---

## The audit log

`AuditPlugin` is always first and can't be turned off. It writes one JSON line per tool call, result and error to
the `platform.audit` logger. The claim service prints these lines to stdout, which Cloud Run sends to Cloud Logging
as structured entries.

```json
{"ts": 1797196611.00, "kind": "tool_call", "tenant": "oem-na", "app": "oem_na__warranty_claim",
 "user": "dealer-2", "session": "s-audit", "invocation": "e-e922e1f1-…", "tool": "check_coverage",
 "args": {"vin": "SAMPLE00000000001", "component": "transmission", "mileage": 42000},
 "function_call_id": "call_1755…", "trace_id": "3e04aa9a7d4f8772c0fdbb1a955eab16", "span_id": "73944ce154cc9e34"}
{"ts": 1797196611.01, "kind": "tool_result", ..., "tool": "check_coverage", "result_sha256": "507a647a…", ...}
```

- `kind` is `tool_call`, `tool_result` or `tool_error`.
- Results are stored as a **SHA-256 digest**, so the audit trail proves what was returned without keeping customer
  data. Arguments are stored in full; redact them in the sink if your arguments carry PII.
- `trace_id` / `span_id` jump straight to the trace. In Cloud Logging:
  `jsonPayload.kind="tool_call" AND jsonPayload.tool="submit_claim"`.

In the dev UI (`adk web`) nothing configures this logger, so audit lines aren't printed there.

---

## Quick diagnosis table

| Question | Look at |
|---|---|
| Why didn't it submit? | Events: was `check_coverage` false, did a plugin block it, or is it waiting for confirmation? |
| Why was it slow? | `mise run traces -- --brief`: longest `generate_content` |
| Which model actually ran? | `generate_content <model>` span name, or `gen_ai.request.model` |
| Did the platform guardrail fire? | `functionResponse` with `"blocked": true`; audit `tool_call` with no matching `tool_result` |
| What did the advisor submit last week? | Audit log by `user` + `tool="submit_claim"`; artifacts bucket for the claim JSON |
| Did the eval fail on the tool path or the wording? | `adk eval` detailed results: `tool_trajectory_avg_score` vs `final_response_match_v2` |
