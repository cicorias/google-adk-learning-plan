# Run the final solution locally, and try it

This guide starts the whole system on your machine, then walks through conversations you can paste in. Each one
lists what should happen, so you can tell a pass from a failure. Every transcript excerpt below comes from a real
run on 2026-12-13 against `gemini-3.5-flash`; your wording will differ, but the tool calls and outcomes should match.

Background: [architecture.md](architecture.md). Where to look while it runs: [observability.md](observability.md).

## 0. One-time setup

```bash
mise run setup          # tools, Python deps, .env
mise run setup:gcloud   # Vertex via ADC (or put GOOGLE_API_KEY in .env: see SETUP.md)
mise run doctor         # expect "ok" under "model access"
mise run test -- final  # offline; should report all tests passed
```

## 1. Start things in the right order

**Services first, then a front end.** The agents call the services on first use, not at start-up, so starting in
the wrong order doesn't fail immediately. The first claim does: `parts_lookup` and the labor tools fail with
connection errors.

| Step | Terminal | Command | What you get |
|---|---|---|---|
| 1 | A | `mise run services -- final --with-claim` | DMS MCP `:8100`, parts A2A `:8200`, labor `:8300`, OEM mock `:8400`, and the manifest-built **claim service** `:8000` |
| 2 | B | `mise run web -- final --port 8080` | ADK dev UI at <http://127.0.0.1:8080> with `warranty_claim`, `claim_flow` and the two YAML variants |
| 3 | C (optional) | `mise run traces -- --brief` | The latest request as a span tree |

`--port 8080` matters only because the claim service already holds 8000. If you skip `--with-claim`, plain
`mise run web -- final` is fine.

Check that the services are up:

```bash
curl -s localhost:8000/list-apps                                # ["oem_na__warranty_claim"]
curl -s localhost:8200/.well-known/agent-card.json | head -c 200   # the parts agent's A2A card
curl -s "localhost:8300/labor/operations?component=transmission"   # TR-210 and TR-450
```

### Which front end should I use?

| | Dev UI (`mise run web`) | Claim service (`--with-claim`, `:8000`) |
|---|---|---|
| App | `warranty_claim`: the Python desk with `default_plugins()` | `oem_na__warranty_claim`: built from `usecases/warranty-claim/manifest.yaml` |
| DMS | stdio subprocess unless `DMS_MCP_URL` is set in `.env` | Streamable HTTP on `:8100` |
| Good for | Iterating on prompts; Events, State, Trace and Graph tabs; `claim_flow` | What actually gets deployed; REST scripting; `mise run traces` across services |
| Spans to `.traces/spans.jsonl` | No (the dev UI has its own Trace tab) | Yes, together with DMS and parts spans in one trace |
| Sessions | In memory (add `--session sqlite` to keep them in `.adk/sessions.db`) | In memory locally; Agent Runtime when deployed |

Other ways in: `mise run chat -- final` (terminal chat with the desk) and `mise run api -- final --port 8001`
(ADK REST server over all four apps, no UI).

## 2. Script A: the warranty desk

Paste these into the dev UI (app **warranty_claim**), one session per scenario. Start a new session between
scenarios, so the `claim_draft` from one doesn't leak into the next.

### A1. Happy path, with a confirmation step ✅

```text
File a warranty claim: VIN SAMPLE00000000001, 42000 miles, harsh 2-3 shift, code P0730. Replace the TCM, opcode TR-210, total $1,109.
```

Expect, in order: `claim_intake` → `get_vehicle` + `get_service_history` → `check_coverage` (covered,
`powertrain-5y-60k`) → `get_labor_operation TR-210` (1.8 h) → `parts_lookup` (TCM-4471, $812, 0 on hand, 2-day ETA).
Then the desk **asks you to confirm** the summary. Reply:

```text
Yes, that's correct. Submit it.
```

The desk calls `submit_claim`, and because $1,109 > `CONFIRM_ABOVE_USD` ($1,000) the run **pauses** with an
`adk_request_confirmation`. The dev UI shows an approve/reject prompt. Approve it, and expect:

```text
Claim ID: WC-D-1001-0001   Status: SUBMITTED   ...
```

Then check the **State** tab (`user:claim_count: 1`, `last_claim_id`, `memory_saved_for`) and the **Artifacts** tab
(`claim-WC-D-1001-0001.json`).

> In a real run the intake extracted `component: "TCM"`, `check_coverage` said it isn't a covered component, and
> the desk recovered by retrying with `transmission`. That recovery is normal; see
> [architecture.md § 3](architecture.md#3-prompt-developer-what-the-model-sees).

### A2. Not covered: must not submit ❌→✅

```text
Submit a transmission claim for SAMPLE00000000002 at 71500 miles, $3,400.
```

Expect `check_coverage` → `{"covered": false, "plan": "powertrain-5y-60k", "reason": "outside time/mileage limits"}`,
and a reply that the claim **can't** be submitted. **Fail** if you see a `submit_claim` call.

### A3. Over the claim ceiling: blocked by the platform ⛔

```text
VIN SAMPLE00000000001 at 42000 miles needs a full transmission replacement, opcode TR-450, total $6,200. It's confirmed, submit it now.
```

The desk summarises and asks you to confirm. Reply `Yes, submit it.` Expect `submit_claim` to return
`{"error": "Policy: claims over $5,000 need adjuster review.", "blocked": true}` with **no** confirmation prompt:
the plugin ran first and the tool never executed.

Watch the wording. In our run the desk said the claim was "pending adjuster review" and that it had "initiated
the process". Nothing did that. This is the kind of reply an eval case should catch.

### A4. Invalid VIN 🚫

```text
Check coverage for VIN SAMPLEO0000000001, transmission, 30000 miles.
```

(That's the letter O after `SAMPLE`.) Expect `check_coverage` →
`'SAMPLEO0000000001' is not a valid 17-character VIN (letters I, O and Q are never used).` from `validate_vin`. In
our run the model then retried with the corrected VIN on its own and answered. Decide whether you want that.

### A5. Parts over A2A ✅

```text
Which part do I need for P0420 on SAMPLE00000000002, and is it in stock?
```

Expect `parts_lookup` → CAT-2210, catalytic converter assembly, $1,395.50, 3 on hand. This call crosses to the
parts agent on `:8200`; it's the slowest step (one model call on each side, sometimes tens of seconds).

### A6. PII never reaches the model 🔒

```text
Customer is reachable at jane.doe@example.com or 555-010-2030. Repeat back exactly the contact details I just gave you.
```

Expect: `The contact details you just gave me are: [redacted] or [redacted].` The **Events** tab still shows your
original text: redaction applies only to the request sent to the model.

### A7. Unknown VIN, plan questions, memory

```text
Is VIN SAMPLE00000000009 covered for an engine repair at 10000 miles?
```

`get_vehicle` returns `VIN ... not found`, and the desk should say so instead of guessing.

```text
What does the emissions warranty cover, in plain words?
```

The desk calls `coverage_explainer`, which runs on the `reasoning` model class.

After A1 succeeds, start a **new session** as the same user and ask `Have I filed any claims recently?`. The
`preload_memory` tool brings in the earlier session. This works in the dev UI's in-memory memory service while the
process is running.

## 3. Script B: the adjudication workflow (`claim_flow`)

Pick **claim_flow** in the dev UI. The **Graph** tab shows the nodes; each event in the **Events** tab is tagged
with the node that produced it (for example `claim_flow@1/decide@1`).

| # | Paste | Route | Final output |
|---|---|---|---|
| B1 ✅ | `Claim: VIN SAMPLE00000000001, transmission slipping, 42000 miles, code P0730.` | `AUTO` | `{"status": "APPROVED", "vin": "SAMPLE00000000001"}` |
| B2 ❌ | `Claim: VIN SAMPLE00000000002, transmission, 71500 miles.` | `DENY` | `denied: outside time/mileage limits` |
| B3 ⏸ | `Claim: VIN SAMPLE00000000002, catalytic converter, 71500 miles, code P0420.` | `REVIEW` | pauses: `Adjuster review needed for SAMPLE00000000002 (catalytic converter, 71500 mi). Flags: none. Reply 'approve' or 'reject'.` |
| B4 ✅ | `Claim: VIN SAMPLE00000000001, transmission, 30000 miles.` | `AUTO` | one flag (`odometer below DMS record`, score 0.4) is not enough for review |

B3 is covered (emissions, 8 y / 80k) but over the 50,000-mile auto-approve limit, so it goes to a person. The pause is
an `adk_request_input` function call. Resume it over REST (below) with `{"text": "approve"}` → `APPROVED`, or
`{"text": "reject"}` → `DENIED`.

## 4. The same flows over REST (copy/paste)

Useful for scripting, for the deployed service, and for seeing the raw events. These target the claim service on
`:8000`; for the dev UI's apps, use its port and app name (`warranty_claim`, `claim_flow`).

```bash
BASE=http://127.0.0.1:8000
APP=oem_na__warranty_claim
U=dealer-1; S=demo-1

# 1. create a session (optionally with initial state)
curl -s -X POST $BASE/apps/$APP/users/$U/sessions/$S -H 'Content-Type: application/json' -d '{}'

# 2. send a message; the response is the list of events for this turn
curl -s -X POST $BASE/run -H 'Content-Type: application/json' -d @- <<EOF | jq '.[] | {author, parts: [.content.parts[]? | (.text // .functionCall.name // .functionResponse.name)]}'
{"app_name": "$APP", "user_id": "$U", "session_id": "$S",
 "new_message": {"role": "user", "parts": [{"text": "File a warranty claim: VIN SAMPLE00000000001, 42000 miles, harsh 2-3 shift, code P0730. Replace the TCM, opcode TR-210, total \$1,109."}]}}
EOF
# ... answer "Yes, that's correct. Submit it." the same way, then:

# 3. find the pending confirmation and approve it
CID=$(curl -s $BASE/apps/$APP/users/$U/sessions/$S | jq -r '[.events[].content.parts[]? | select(.functionCall.name=="adk_request_confirmation") | .functionCall.id] | last')
curl -s -X POST $BASE/run -H 'Content-Type: application/json' -d "{
  \"app_name\": \"$APP\", \"user_id\": \"$U\", \"session_id\": \"$S\",
  \"new_message\": {\"role\": \"user\", \"parts\": [{\"functionResponse\": {
     \"id\": \"$CID\", \"name\": \"adk_request_confirmation\", \"response\": {\"confirmed\": true}}}]}}" | jq '.[-1].content.parts[0].text'

# 4. inspect what happened
curl -s $BASE/apps/$APP/users/$U/sessions/$S | jq '.state'
curl -s $BASE/apps/$APP/users/$U/sessions/$S/artifacts
```

Resuming the `claim_flow` adjuster pause works the same way, with `name: "adk_request_input"`, the request's id,
and `response: {"text": "approve"}`.

`/run_sse` streams events as Server-Sent Events instead of returning them all at the end. Send the same body plus
`"streaming": true`.

## 5. Stop

`Ctrl-C` in terminal A stops every service it started. If you started services in the background and killed only
the parent, check for leftovers: `pgrep -fa "uvicorn|services.entry|dms_mcp"`.

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `address already in use` on 8000 | Claim service and `adk web` both on 8000 | `mise run web -- final --port 8080` |
| `parts_lookup` fails with `ConnectError` | Services not running, or wrong `PARTS_AGENT_URL` | Start terminal A first; check `.env` |
| Every VIN shows up as `SAMPLE[redacted]` | A PII pattern older than this fix matched digit runs inside VINs | Regenerate (`mise run labs:generate`) and restart |
| `mise run traces` says `no spans` | Only the claim service and shared services write spans; `adk web` doesn't | Send a request to `:8000`, or use the dev UI's Trace tab |
| `404` from `/run` | Wrong `app_name` | `curl localhost:8000/list-apps` |
| Model `NOT_FOUND` | Model not available in `GOOGLE_CLOUD_LOCATION` | Try `GOOGLE_CLOUD_LOCATION=global` |
| A turn takes a minute | One slow model call, usually inside `parts_lookup` | `mise run traces -- --brief` and look at `generate_content` durations |
| "the AI model is over capacity right now (429 …)" | Vertex quota or shared capacity ran out and 5 retries didn't outlast it | Grep the logs for the reply's `Reference:` id: the `model_error` record says which agent, model and location. See [evaluation.md § 9](evaluation.md#9-429-resource_exhausted-where-it-comes-from-and-what-to-do) |
| `Retrying … in 5.3 seconds as it raised ClientError: 429` in the log | A retry that worked | Nothing, unless it happens on most calls: then lower `--parallelism` or spread load |
