# ADK Zero-to-Hero: a 10-day plan for platform architects

**Audience:** cloud and agent architects designing a multi-tenant agent hosting platform on GCP.
**Running sample:** automotive warranty claim creation. The scenario and its data are fictitious and written from public sources; any resemblance to real systems, companies or processes is coincidental ([DISCLAIMER.md](../DISCLAIMER.md)).
**Time:** 10 working days of 2–3 hrs each, plus a 2-day capstone that can be squeezed into 1.

**Verified against:** `google-adk` **2.16.1** (PyPI, released 2026-12-09), installed and read at source level; [adk.dev](https://adk.dev); [github.com/google/adk-python](https://github.com/google/adk-python) (CHANGELOG.md on `main`); Google Cloud docs. Checked on **2026-12-10**. Code marked ✅ was executed against 2.16.1 (tool and function paths, without a live LLM call). Everything else was checked against source signatures.

Status markers used in this plan:
- 🟡 **Preview / experimental**
- 🔴 **Deprecated**
- 🆕 **Changed recently**

---

## 0. Read this first: what changed recently

Much published ADK material, including most blog posts and the 1.x tutorials, is now out of date. Know these changes before Day 1:

| Change | Since | Impact |
|---|---|---|
| **ADK 2.0**: agents run as nodes in a graph engine. `BaseAgent` subclasses `BaseNode`. Events gain `node_info`/`output`. | 2.0.0 (2026-05-19) | Every "how ADK runs" mental model from 1.x needs updating. [adk.dev/2.0/adk-python/](https://adk.dev/2.0/adk-python/) |
| 🔴 `SequentialAgent` / `ParallelAgent` / `LoopAgent` are **deprecated** in favour of **`google.adk.Workflow`** (graph workflows, GA). | Workflow GA in 2.0; deprecation flagged in README in 2.13.0 | Learn `Workflow` first. Learn the old agents only to read existing code. Caveat: a `Workflow` **cannot yet be an `LlmAgent` sub-agent**. |
| `Context` unifies `CallbackContext` and `ToolContext`; both names are now aliases of `google.adk.agents.Context`. | 2.x | A single context type in tools, callbacks and nodes. |
| 🔴 `Runner(plugins=…)` is deprecated → use `App(plugins=…)` + `Runner(app=…)`. `App` graduated from experimental. | 2.14.0 | `App` is the unit your platform wraps. |
| 🔴 `LlmAgent.global_instruction` is deprecated → `GlobalInstructionPlugin`. | 2.x | Platform-wide instructions belong in plugins. |
| **A2A graduated to stable.** a2a-sdk `>=0.3.4,<2` (1.x speaks protocol 1.0). `adk generate_agent_card` added. | 2.14.0 | A2A is now safe as a platform primitive. 🆕 2.16.0 bounds the in-memory task store (1 h, 10k tasks, user-scoped). |
| Evaluation and user simulation graduated from experimental. `--num_runs`, `--parallelism`, pass@k added. | 2.14.0 / 2.15.0 | Eval gates are production-viable. |
| Telemetry **schema v2** is the default: `invoke_workflow`/`invoke_node` spans, no `call_llm` span, OTel GenAI semconv 1.44. The v1 schema is supported until at least 2027-03-31. | 2.13.0+ | Write dashboards against v2 names. |
| **MCP is a separate extra** (`google-adk[mcp]`) and the pin admits **mcp 2.x**, where `FastMCP` became `mcp.server.mcpserver.MCPServer`. `MCPToolset` → `McpToolset` (the old name is deprecated). | 2.x | Pin `mcp` deliberately. |
| **Vertex AI Agent Engine → "Agent Runtime"**, inside **Gemini Enterprise Agent Platform**. The CLI is still `adk deploy agent_engine`; the API resource is still `reasoningEngines`. `GOOGLE_GENAI_USE_VERTEXAI` → `GOOGLE_GENAI_USE_ENTERPRISE`. | 2.3.0 / 2.12.0 | Docs moved to `docs.cloud.google.com/gemini-enterprise-agent-platform/…` |
| **Agent Starter Pack archived** (2026-11-15) → replaced by **`google/agents-cli`**. | Nov 2026 | Use agents-cli for scaffolding and CI/CD templates. |
| Native Claude support: any `claude-*` model string resolves to the `Claude` class (Claude on Vertex). | 2.9.0 | No LiteLLM needed for Claude on Vertex. |

---

## Lab environment and repo layout

**The labs are runnable.** Every day below has a matching `labs/dayNN/start` (work here) and `labs/dayNN/solution`, and [`solution/`](../solution/README.md) holds the full final solution. Each lesson ships offline tests that use a scripted model, so you can check your work without credentials. Tooling is [mise](https://mise.jdx.dev) and uv only:

```bash
mise run setup               # Python 3.14, uv, Node, gcloud, Terraform; deps; .env; agents-cli + ADK skills (Claude Code)
mise run test -- 3 --start   # day 3's tests fail until you finish its TODOs
mise run services -- 3       # DMS MCP (8100), labor API (8300), later the parts A2A agent (8200)
mise run web -- 3 --start    # adk web on your work (needs a model: GOOGLE_API_KEY or Vertex in .env)
mise run diff -- 3           # compare with the reference
```

The code in the sections below is illustrative. The labs' code is the verified version, and each lesson's README lists its TODOs. Behaviour that surprised me while building the labs is collected in [TIPS.md](../TIPS.md).

Layout of every lab tree (it grows lesson by lesson):

```
agents/warranty_claim/       the use case: desk agent, tools, callbacks, evals (days 1-9)
agents/claim_flow/           claim adjudication as a graph Workflow (day 2)
agents/*_yaml/               config-driven variants (day 10)
dms_mcp/                     mock Dealer Management System, an MCP server (day 3)
labor_api/                   labor-times REST API + OpenAPI spec (day 3)
parts_agent/                 shared parts-lookup agent over A2A (day 4)
oem_claims/                  mock OEM claims API needing a user token (day 7)
platform_kit/                what the PLATFORM ships: plugins, telemetry, auth, models, manifest (days 6-11)
usecases/warranty-claim/     the onboarding bundle: manifest.yaml + ADK YAML + evals (capstone)
services/, Dockerfile, deploy/terraform/   one image, five roles; foundation infra (capstone)
tests/                       offline tests per lesson
```

**Design principle for the whole plan:** keep two columns in mind every day. Column 1 is *what a use-case team writes*. Column 2 is *what the platform injects*. The "Platform implications" section of each day is about where the line between them falls.

---

## Day 1: LlmAgent and multi-agent trees

**Objectives**
- Understand the 2.x runtime: `Runner` → `App` → root node → events → `SessionService`.
- Build an `LlmAgent` with instructions, state templating, `output_key` and `output_schema`.
- Understand delegation: `transfer_to_agent` (LLM-driven handoff) versus 🆕 `mode='task'|'single_turn'` sub-agents exposed as tools.

**Read**
- [adk.dev/get-started/](https://adk.dev/get-started/) (quickstart)
- [adk.dev/agents/llm-agents/](https://adk.dev/agents/llm-agents/)
- [adk.dev/agents/multi-agents/](https://adk.dev/agents/multi-agents/)
- [adk.dev/workflows/collaboration/](https://adk.dev/workflows/collaboration/): 🆕 agent `mode` (`chat` / `task` / `single_turn`), `finish_task`
- [adk.dev/apps/](https://adk.dev/apps/): the `App` container
- [adk.dev/2.0/adk-python/](https://adk.dev/2.0/adk-python/): the 2.0 breaking changes. Read it now, even though it is short.

**Key facts (verified)**
- Imports: `from google.adk import Agent, Context, Event, Runner, Workflow`. Note that `from google.adk import START` raises ImportError; use the string `"START"` or `google.adk.workflow.START`.
- `model` is inherited from the parent if unset. The library default is `gemini-3.5-flash`.
- `static_instruction` is a cache-friendly prefix. `instruction` supports `{state_key}` templating.
- `output_schema` now works together with tools. `include_contents='none'` gives a stateless agent.
- Transfer targets are sub-agents, plus the parent and peers unless `disallow_transfer_to_parent/peers` is set.
- `task` sub-agents must be leaves. Don't set `mode` on the root agent. `task` mode is disabled inside graph workflows (v2.0.0).

**Lab 1: claim intake agent tree**

Create `warranty_claim/agent.py`:

```python
from google.adk import Agent
from google.adk.apps import App

MODEL = "gemini-3.5-flash"

coverage_explainer = Agent(
    name="coverage_explainer", model=MODEL,
    description="Explains warranty coverage terms (powertrain, bumper-to-bumper, emissions).",
    instruction="Explain coverage plainly. Never promise approval.",
)

claim_intake = Agent(
    name="claim_intake", model=MODEL, mode="single_turn",
    description="Extracts VIN, mileage, symptom, and DTC codes from a customer/dealer message.",
    instruction="Extract fields. If a field is missing, set it to null.",
    output_schema=ClaimDraft,            # pydantic model: vin, mileage, symptom, dtc_codes[]
    output_key="claim_draft",
)

root_agent = Agent(
    name="warranty_desk", model=MODEL,
    instruction=("You help dealers file warranty claims. Use claim_intake to structure the claim, "
                 "hand off to coverage_explainer for policy questions. Current draft: {claim_draft?}"),
    sub_agents=[claim_intake, coverage_explainer],
)
app = App(name="warranty_claim", root_agent=root_agent)
```

Then:
1. Run `adk web warranty/`. In the Events tab, watch for `transfer_to_agent` versus the `claim_intake` delegation tool call.
2. Run `adk run warranty/warranty_claim` for a CLI session.
3. Switch `claim_intake` to `mode="chat"` and watch the behaviour change.

**Quiz**
1. What does `output_key` do, and which `Context` mechanism actually persists it?
2. Name the three agent `mode`s in 2.x and how each is reached from a parent.
3. When does `transfer_to_agent` let an agent hand control to a *peer*?
4. Why should the root agent expose an `App`, not just `root_agent`?
5. What does `{claim_draft?}` mean in an instruction, versus `{claim_draft}`?

**Platform implications**
- **Platform owns:** the `App` wrapper (plugins, compaction, caching, resumability), the default model policy, `RunConfig` limits (`max_llm_calls`, which defaults from `ADK_MAX_LLM_CALLS`), and session services.
- **Use case owns:** the agent tree, instructions, schemas.
- Make the manifest describe *agents and tools*. The platform constructs the `App` around them; tenants should never construct `Runner`s.
- Agent names must be valid Python identifiers and unique within a tree. Namespace them per tenant in telemetry (`gen_ai.agent.name` is not tenant-scoped).

<details><summary>Answers</summary>

1. It saves the agent's final text (or structured output) into `state[output_key]`. Persistence happens through `EventActions.state_delta`, which the SessionService applies on `append_event`.
2. `chat`: reached via `transfer_to_agent`, and takes over the conversation. `task`: exposed as a tool, and returns via `finish_task`. `single_turn`: exposed as a tool, returns automatically, and can run in parallel.
3. When `disallow_transfer_to_peers` is False on the transferring agent (and the target is a `chat`-mode sibling).
4. `App` carries plugins, events compaction, context cache and resumability config. `Runner(plugins=)` is deprecated.
5. `?` makes it optional: a missing key renders as empty instead of raising.
</details>

---

## Day 2: Workflows (graph `Workflow` plus legacy workflow agents)

**Objectives**
- Build deterministic orchestration with `Workflow` graphs: edges, routes, function nodes, agents as nodes, joins, retries and timeouts.
- Know the legacy `SequentialAgent` / `ParallelAgent` / `LoopAgent` well enough to migrate them.
- Write a custom node, or a custom agent, and know when to.

**Read**
- [adk.dev/graphs/](https://adk.dev/graphs/) (overview), plus `graphs/routes/`, `graphs/data-handling/`, `graphs/human-input/`, `graphs/retry/`
- [adk.dev/graphs/dynamic/](https://adk.dev/graphs/dynamic/): `@node` with `ctx.run_node(...)` for code-driven loops
- [adk.dev/agents/workflow-agents/](https://adk.dev/agents/workflow-agents/): 🔴 now labelled "Deprecated: use graph-based workflows"
- [adk.dev/agents/custom-agents/](https://adk.dev/agents/custom-agents/): carries a "superseded since ADK 2.0" banner
- [github.com/google/adk-python/blob/main/CHANGELOG.md](https://github.com/google/adk-python/blob/main/CHANGELOG.md): 🆕 2.16.0 **breaking change**: `Workflow.retry_config` is frozen, and a child's policy *replaces* the parent's

**Key facts**
- `from google.adk.workflow import START, node, Node, FunctionNode, JoinNode, BaseNode, Edge, DEFAULT_ROUTE, RetryConfig, NodeTimeoutError`.
- Nodes can be agents, plain functions, tools or nested Workflows.
- A node's return value becomes the next node's `node_input`.
- A node routes by returning `Event(route="X", output=...)`. An edge `(router, {"X": a, "Y": b})` dispatches on the route.
- Agents used as workflow nodes default to `single_turn`.
- `BaseNode` supports `retry_config`, `timeout`, `input_schema`, `output_schema`, `state_schema`, `rerun_on_resume`.
- Legacy: `LoopAgent(max_iterations=…)` ends on `actions.escalate` (the `exit_loop` tool). These classes emit `DeprecationWarning`, but remain the only way to nest a pipeline *under an LlmAgent*.

**Lab 2: claim pipeline as a graph** ✅ (the routing pattern below ran on 2.16.1)

```python
from google.adk import Workflow, Event, Context

def intake(node_input: str, ctx: Context):
    ctx.state["claim_text"] = node_input
    return {"vin": "SAMPLE00000000001", "mileage": 42000, "component": "transmission"}  # Day 3: real lookup

def triage(node_input: dict):
    return Event(route="AUTO" if node_input["mileage"] < 60000 else "REVIEW", output=node_input)

def auto_approve(node_input: dict, ctx: Context):
    return f"auto-approved {node_input['vin']} (claim: {ctx.state.get('claim_text')})"

def human_review(node_input: dict):
    return f"queued for review {node_input['vin']}"

claim_flow = Workflow(name="claim_flow", edges=[
    ("START", intake, triage),
    (triage, {"AUTO": auto_approve, "REVIEW": human_review}),
])
```

Extensions:
1. Replace `intake` with the Day 1 `claim_intake` agent as a node.
2. Add a fan-out with `JoinNode`: eligibility check ∥ fraud-signal check → join.
3. Add `RetryConfig` on a flaky node, and a `timeout`.
4. Use `graphs/human-input` to pause `human_review` for an adjuster's decision (needs `ResumabilityConfig(is_resumable=True)` on `App`).
5. Rewrite the same flow as `SequentialAgent` + `ParallelAgent` and compare the traces in `adk web`. Then delete it.

**Quiz**
1. How does data flow between workflow nodes, and how do you route conditionally?
2. Why can't you put `claim_flow` in an `LlmAgent`'s `sub_agents` today, and what are the workarounds?
3. What changed about `retry_config` inheritance in 2.16.0?
4. When would you still write a custom `BaseNode`/`BaseAgent` instead of a function node?
5. What does `rerun_on_resume` control, and why does it matter for human-in-the-loop?

**Platform implications**
- `Workflow` is the natural target for manifest-declared **flows**. The YAML loader can already build Workflows (`agent_class: Workflow`, plus `edges` in chain, routing-map or explicit form, since 2.9.0). Your manifest can either compile to ADK YAML or construct graphs directly.
- Deterministic edges are auditable and eval-able. Prefer them for regulated steps (coverage decision, payout) and keep the LLM to extraction and explanation.
- Resumable workflows need a durable `SessionService` and resumability enabled. That is a platform service-level commitment: paused claims may wait days.
- 2.0 warns that broad `except BaseException` in node code breaks retries and HITL pauses. Lint tenant code for it.

<details><summary>Answers</summary>

1. The return value of a node becomes the next node's `node_input` (state is also shared via `ctx.state`). Routing works by returning `Event(route=...)` with a dict edge mapping route → node.
2. The deprecation notice says "Workflow cannot yet be used as an LlmAgent sub-agent". Workarounds: make the Workflow the root and call agents as nodes, wrap the logic in a legacy Sequential agent, or expose the workflow behind A2A/AgentTool.
3. `retry_config` became frozen, and a child node's own policy replaces (rather than merges with) the parent's.
4. For custom streaming, complex internal state machines, or integrating external runtimes. Note the docs' warning that legacy `_run_async_impl` overrides may interact poorly with the graph engine; prefer `BaseNode._run_impl`.
5. Whether a node re-executes when an invocation resumes after a pause. It's needed so the node can observe the human input that resolved the pause.
</details>

---

## Day 3: Tools (function, OpenAPI, MCP, agent-as-tool)

**Objectives**
- Function tools with `Context` injection, long-running tools and tool confirmation (HITL).
- Generate tools from an OpenAPI spec, with auth.
- Consume an MCP server over stdio and Streamable HTTP; expose an agent *as* an MCP server.
- `AgentTool` versus `sub_agents`.

**Read**
- [adk.dev/tools-custom/](https://adk.dev/tools-custom/) and [adk.dev/tools-custom/function-tools/](https://adk.dev/tools-custom/function-tools/)
- [adk.dev/tools-custom/confirmation/](https://adk.dev/tools-custom/confirmation/)
- [adk.dev/tools-custom/openapi-tools/](https://adk.dev/tools-custom/openapi-tools/)
- [adk.dev/tools-custom/mcp-tools/](https://adk.dev/tools-custom/mcp-tools/) and [adk.dev/mcp/](https://adk.dev/mcp/)
- [adk.dev/tools-custom/mcp-tools/agent-as-server/](https://adk.dev/tools-custom/mcp-tools/agent-as-server/) (`to_mcp_server`, 2.5.0+)
- Samples: [github.com/google/adk-python/tree/main/contributing/samples](https://github.com/google/adk-python/tree/main/contributing/samples) (`mcp/`, `hitl/`)

**Key facts**
- `Context` is injected into any parameter typed `Context`/`ToolContext`/`CallbackContext` (or named `tool_context`), and is hidden from the schema.
- `FunctionTool(func, require_confirmation=True | callable)` emits an `adk_request_confirmation` call. The client replies `{"confirmed": bool, "payload": …}`.
- `OpenAPIToolset(spec_str=…, spec_str_type="yaml", auth_scheme=…, auth_credential=…, tool_filter=…, header_provider=…)`. operationId `getPart` becomes the tool `get_part`.
- 🆕 SSRF protection (2.13.0): **private, localhost and metadata addresses are refused by default**. Set `allow_private_network_access=True` for local labs.
- `McpToolset(connection_params=StdioConnectionParams | SseConnectionParams | StreamableHTTPConnectionParams, tool_filter, tool_name_prefix, header_provider, auth_scheme, require_confirmation, use_mcp_resources, …)`.
- 🆕 MCP span context is injected into the MCP `_meta` field, not into HTTP headers.
- `AgentTool(agent, skip_summarization=False)`: the child runs as a function call and control returns to the parent. `sub_agents` transfers control instead.

**Lab 3: mock DMS over MCP** ✅ (both snippets ran on 2.16.1 with mcp 2.3.0)

`dms_mcp/server.py`:

```python
from mcp.server.mcpserver import MCPServer      # mcp>=2.  On mcp 1.x: from mcp.server.fastmcp import FastMCP
mcp = MCPServer("dms")

@mcp.tool()
def get_vehicle(vin: str) -> dict:
    """Look up a vehicle in the dealer management system by VIN."""
    return {"vin": vin, "model": "Sedan X", "year": 2023, "in_service": "2023-04-02", "mileage": 42000}

@mcp.tool()
def get_service_history(vin: str) -> list[dict]:
    """Return repair orders for a VIN."""
    return [{"ro": "RO-1009", "date": "2026-10-01", "complaint": "harsh 2-3 shift", "dtc": ["P0730"]}]

@mcp.tool()
def check_coverage(vin: str, component: str, mileage: int) -> dict:
    """Check whether a component is covered for the given mileage."""
    return {"covered": component == "transmission" and mileage < 60000, "plan": "powertrain-5y-60k"}

if __name__ == "__main__":
    import sys; mcp.run(transport=sys.argv[1] if len(sys.argv) > 1 else "stdio")
```

In `warranty_claim/agent.py`, add:

```python
import sys
from mcp import StdioServerParameters
from google.adk.tools import FunctionTool, AgentTool
from google.adk.tools.mcp_tool import McpToolset, StdioConnectionParams, StreamableHTTPConnectionParams

dms = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(command=sys.executable, args=["dms_mcp/server.py"]), timeout=10),
    tool_filter=["get_vehicle", "get_service_history", "check_coverage"],
)
# Later (shared deployment): python dms_mcp/server.py streamable-http  ->  http://127.0.0.1:8000/mcp
# dms = McpToolset(connection_params=StreamableHTTPConnectionParams(url=".../mcp"),
#                  header_provider=lambda ctx: {"X-Tenant": ctx.state.get("app:tenant", "")})

def submit_claim(vin: str, component: str, amount_usd: float, ctx: Context) -> dict:
    """Submit a warranty claim to the OEM."""
    ctx.state["last_claim_id"] = "WC-0001"
    return {"claim_id": "WC-0001", "status": "SUBMITTED"}

submit = FunctionTool(submit_claim, require_confirmation=lambda vin, component, amount_usd, **_: amount_usd > 1000)
root_agent.tools = [dms, submit, AgentTool(agent=coverage_explainer)]  # set these in the constructor in real code
```

Also:
1. Write an OpenAPI 3 spec for a "labor-times" REST API (`GET /labor/{opcode}`) and load it with `OpenAPIToolset`. Watch it fail on localhost until you set `allow_private_network_access=True`. That failure is intended behaviour, and you just met your first platform safeguard.
2. Expose `warranty_desk` itself via `to_mcp_server(root_agent)` and connect from any MCP client.

**Quiz**
1. How does ADK decide which tool parameter receives the `Context`?
2. What is the wire-level protocol of tool confirmation, and what does the client send back?
3. Why does `OpenAPIToolset` refuse `http://localhost:8080` by default, and which other hosts are blocked?
4. `AgentTool` versus `sub_agents`: which keeps control in the parent, and what does `skip_summarization` do?
5. With mcp 2.x installed, what breaks in 1.x-era MCP server samples?

**Platform implications**
- The manifest declares **tools by reference**: MCP endpoint plus filter, OpenAPI spec URI plus auth binding, or a named function from a platform-approved package. The platform instantiates the toolsets and, crucially, owns `header_provider` (tenant, correlation and identity headers) and `tool_filter` (an allowlist per tenant).
- **Shared MCP servers should use Streamable HTTP** behind your gateway. stdio is per-process and doesn't fit multi-tenancy.
- Consider `google.adk.integrations.agent_registry.AgentRegistry` (Cloud API/Agent Registry: `get_mcp_toolset`, `get_remote_a2a_agent`) as the discovery backend for shared tools. 🔴 `tools/api_registry.py` is deprecated in its favour.
- Turn `require_confirmation` into a *policy* the platform can force on (for example, any tool tagged `side_effect: write` with amount > threshold), not something each tenant remembers.

<details><summary>Answers</summary>

1. By type annotation (`Context`, `ToolContext` or `CallbackContext`), falling back to the parameter name `tool_context`. The parameter is excluded from the declared schema.
2. ADK emits a function call `adk_request_confirmation` carrying the hint and payload. The client sends a `FunctionResponse` with `{"confirmed": true|false, "payload": ...}`.
3. SSRF protection added in 2.13.0. It also blocks private and link-local IPs (including cloud metadata), `metadata.goog` and `*.internal`/`*.local`. Override with `allow_private_network_access=True`.
4. `AgentTool` keeps control in the parent. `skip_summarization=True` returns the child's output verbatim without a second LLM pass.
5. `from mcp.server.fastmcp import FastMCP` fails. FastMCP was renamed `MCPServer` in `mcp.server.mcpserver`. The fix is to change the import or pin `mcp<2`.
</details>

---

## Day 4: A2A (exposing and consuming agents)

**Objectives**
- Expose an ADK agent as an A2A server with a generated agent card.
- Consume it with `RemoteA2aAgent` as a sub-agent or via `AgentTool`.
- Understand the protocol version, auth, task store and trace-propagation gaps.

**Read**
- [adk.dev/a2a/](https://adk.dev/a2a/) and [adk.dev/a2a/intro/](https://adk.dev/a2a/intro/)
- [adk.dev/a2a/quickstart-exposing/](https://adk.dev/a2a/quickstart-exposing/) and [adk.dev/a2a/quickstart-consuming/](https://adk.dev/a2a/quickstart-consuming/)
- Samples: `contributing/samples/a2a/` (`a2a_basic`, `a2a_auth`, `a2a_human_in_loop`, `a2a_state_forwarding`)
- A2A protocol: [a2a-protocol.org](https://a2a-protocol.org)

**Key facts**
- 🆕 **Stable since 2.14.0**. a2a-sdk `>=0.3.4,<2`; with 1.x the generated card advertises **protocol 1.0** at `/.well-known/agent-card.json`. The docs' sample card still shows 0.2.6, which is out of date.
- Expose: `from google.adk.a2a.utils.agent_to_a2a import to_a2a`. `to_a2a(agent | Workflow, host, port, agent_card=None, task_store=None, security_schemes=…, runner=…)` returns a Starlette app. `port` is only written into the card, so it must match uvicorn's port.
- Alternatively: `adk api_server --a2a` mounts agent folders that contain an `agent.json` at `/a2a/{app}`. `adk generate_agent_card` writes the card.
- Consume: `from google.adk.a2a.agent import RemoteA2aAgent` (the old path `google.adk.agents.remote_a2a_agent` still works). `RemoteA2aAgent(name, agent_card=<URL|path|AgentCard>, auth_scheme=…, auth_credential=…, a2a_client_factory=…, a2a_request_meta_provider=…)`.
- 🆕 2.16.0: the default in-memory task store keeps tasks for 1 h, holds at most 10k, and scopes them to the creating user. **Use a durable task store in production.**
- ⚠️ **ADK does not propagate W3C trace context over A2A by itself.** See Day 8.

**Lab 4: shared parts-lookup agent** ✅ (card serving and card resolution ran; no LLM round-trip)

`parts_agent/agent.py`:

```python
from google.adk import Agent
from google.adk.a2a.utils.agent_to_a2a import to_a2a

def find_parts(dtc_code: str, model: str) -> list[dict]:
    """Find candidate replacement parts for a diagnostic trouble code."""
    return [{"part_no": "TCM-4471", "desc": "Transmission control module", "price_usd": 812.0}]

def part_availability(part_no: str, dealer_id: str) -> dict:
    """Check part stock at a dealer / regional DC."""
    return {"part_no": part_no, "on_hand": 0, "dc_eta_days": 2}

root_agent = Agent(name="parts_lookup", model="gemini-3.5-flash",
                   description="Shared OEM parts catalog: map DTCs to parts, check availability.",
                   instruction="Answer only from tool results.", tools=[find_parts, part_availability])
a2a_app = to_a2a(root_agent, port=8001)
# uvicorn parts_agent.agent:a2a_app --port 8001
# curl localhost:8001/.well-known/agent-card.json | jq
```

In the claim agent:

```python
from google.adk.a2a.agent import RemoteA2aAgent
parts = RemoteA2aAgent(name="parts_lookup", description="Shared OEM parts catalog",
                       agent_card="http://localhost:8001/.well-known/agent-card.json")
# Option A: sub_agents=[..., parts]   (transfer: parts agent talks to the user)
# Option B: tools=[AgentTool(agent=parts)]   (parent keeps control; usually right for a shared service)
```

Then:
1. Run both processes. Inspect the A2A JSON-RPC traffic: task, message, artifact.
2. Add `a2a_request_meta_provider` to forward `tenant_id` and `claim_id` as request metadata.
3. Add an API-key `security_schemes` entry to the card and pass `auth_scheme`/`auth_credential` on the consumer.

**Quiz**
1. What URL path serves the agent card, and which protocol version does ADK 2.16 advertise with a2a-sdk 1.x?
2. Why must the `port` argument of `to_a2a` match the uvicorn port?
3. Sub-agent versus `AgentTool` wrapping of a `RemoteA2aAgent`: what is the trade-off for a shared platform agent?
4. What changed about the default task store in 2.16.0, and why does it matter for multi-tenancy?
5. Which ADK hooks let you attach custom metadata (tenant, correlation id) to outbound A2A requests?

**Platform implications**
- **Shared A2A agents are platform-owned services** with their own lifecycle, SLOs and card. Use-case manifests declare *dependencies* on them by registry name, never by raw URL. The platform resolves names to cards (Agent Registry or your own catalog) and injects auth.
- Card governance matters: the card advertises skills and security schemes to every consumer. Version it and review it like an API contract.
- Tenant isolation across A2A: forward tenant and end-user context in request metadata, and enforce it server-side (the 2.16 task store is user-scoped, not tenant-scoped).
- Prefer `AgentTool(RemoteA2aAgent)` for shared services, so the calling use case keeps conversational control and its own audit trail.
- On Agent Runtime, A2A agent hosting is 🟡 **Preview**. On Cloud Run or GKE it's simply your Starlette app.

<details><summary>Answers</summary>

1. `/.well-known/agent-card.json`, advertising protocol `"1.0"`.
2. `port` is only written into the generated card's URL. If it differs, clients get a card pointing at the wrong endpoint.
3. As a sub-agent, the remote agent takes over the conversation (transfer), which is right for a specialist conversation. `AgentTool` keeps control and audit in the caller and is usually right for a shared service.
4. It is now bounded (1 h retention, 10k tasks) and scoped to the creating user. It's still in-memory and not tenant-aware, so production needs a durable, tenant-partitioned store.
5. `a2a_request_meta_provider`, `A2aRemoteAgentConfig` (request interceptors) and a custom `a2a_client_factory`/httpx client.
</details>

---

## Day 5: Sessions, state, memory and artifacts

**Objectives**
- Choose and configure SessionService backends. Master state scopes and state deltas.
- Use rewind, events compaction and context caching.
- Use long-term memory (Memory Bank, RAG, SQLite) and versioned artifacts.

**Read**
- [adk.dev/sessions/](https://adk.dev/sessions/), [adk.dev/sessions/session/](https://adk.dev/sessions/session/), [adk.dev/sessions/state/](https://adk.dev/sessions/state/)
- [adk.dev/sessions/session/rewind/](https://adk.dev/sessions/session/rewind/), and the migration notes under [adk.dev/sessions/session/migrate/](https://adk.dev/sessions/session/migrate/)
- [adk.dev/sessions/memory/](https://adk.dev/sessions/memory/)
- [adk.dev/artifacts/](https://adk.dev/artifacts/)
- [adk.dev/context/compaction/](https://adk.dev/context/compaction/) and [adk.dev/context/caching/](https://adk.dev/context/caching/)
- [docs.cloud.google.com/gemini-enterprise-agent-platform/scale/sessions](https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/sessions) and [docs.cloud.google.com/gemini-enterprise-agent-platform/scale/memory-bank](https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/memory-bank)

**Key facts**
- Session services:
  - `InMemorySessionService`
  - `DatabaseSessionService(db_url=…)` (async SQLAlchemy, `[db]` extra)
  - `SqliteSessionService`
  - `VertexAiSessionService(project, location, agent_engine_id)`, i.e. Agent Platform Sessions
  - 🟡 `BufferedSessionService` (2.15.0, experimental) and MongoDB sessions (experimental)
  - URI form for the CLI and `get_fast_api_app`: `agentengine://<id>`, `sqlite://…`, `postgresql+asyncpg://…`, `memory://`
- State prefixes: none (session scope), `user:`, `app:`, `temp:` (one invocation only; never persisted, excluded from rewind).
- Write state via `ctx.state[...]` (recorded into `actions.state_delta`), `output_key`, or `EventActions(state_delta=…)`. **Never mutate `session.state` directly.**
- 🆕 2.0: events gained `node_info`/`output`. If you hand-rolled a session DB schema, migrate it.
- Rewind: `runner.rewind_async(user_id=, session_id=, rewind_before_invocation_id=)` appends a compensating event. Nothing is deleted. Exposed over REST since 2.14.0.
- Memory: `InMemoryMemoryService`, `SqliteMemoryService` (FTS5), `VertexAiMemoryBankService(project, location, agent_engine_id, credentials=…)`, `VertexAiRagMemoryService`. Tools: `load_memory` (model-invoked) and `preload_memory` (injected each turn).
- Artifacts: `InMemoryArtifactService`, `GcsArtifactService(bucket_name)`, `FileArtifactService`. Versions start at 0. A `user:` filename prefix makes an artifact user-scoped. `ctx.save_artifact(filename, types.Part, custom_metadata=…)`.
- `App(events_compaction_config=EventsCompactionConfig(...), context_cache_config=ContextCacheConfig(...))`.

**Lab 5: durable claims**
1. Switch to `adk web --session_service_uri sqlite:///./sessions.db warranty/`. Restart the server and resume a claim.
2. State design: `app:labor_rate_table` (shared), `user:dealer_id` (per dealer user), `claim_draft` (session), `temp:dms_raw` (scratch).
3. Add a tool that saves the uploaded repair-order PDF and a photo of the failed part as artifacts (`ctx.save_artifact`), with `custom_metadata={"claim_id": …}`. List the versions.
4. Add `preload_memory` and an `after_agent_callback` that calls `ctx.add_session_to_memory()` when a claim is submitted. Later sessions for the same VIN should recall the prior claims.
5. Rewind a session to before a wrong VIN was entered, and inspect the events.
6. Turn on compaction (`compaction_interval=5`) and diff the LLM request sizes in traces.

**Quiz**
1. Which state prefix is never persisted, and what else does it skip?
2. Why must state changes go through `Context`/`EventActions` rather than `session.state`?
3. How does rewind preserve auditability?
4. `load_memory` versus `preload_memory`: cost and latency trade-offs?
5. How do you make an artifact visible across all of a user's sessions?

**Platform implications**
- **The platform owns every service backend.** The manifest selects a *class* of storage (for example `sessions: durable`, `memory: memory-bank`, `artifacts: gcs`), not connection strings. Map these to per-tenant resources: a separate Agent Platform Sessions engine per tenant or per environment, a GCS bucket or prefix with CMEK per tenant, and a database schema per tenant.
- `app:` state is **per ADK app name, not per tenant**. If several tenants share one app name, you leak data. Make the app name tenant-qualified.
- Agent Platform Sessions and Memory Bank started billing on **2026-09-01** (storage $0.30/GiB-mo plus operations). Add them to tenant chargeback.
- Rewind and append-only events are a good *foundation* for audit, but they are mutable at the database level. See the gap list.

<details><summary>Answers</summary>

1. `temp:`. It is also excluded from rewind deltas and dropped by `VertexAiSessionService.create_session`.
2. Only deltas recorded on events are persisted by `append_event` and replayable. Direct mutation is lost or inconsistent across replicas.
3. It appends a compensating rewind event computed from history. Original events remain.
4. `load_memory` costs an extra tool round-trip only when the model asks. `preload_memory` adds retrieval latency and tokens on every turn, but never misses.
5. Save it without a `session_id` (user scope) or prefix the filename with `user:`.
</details>

---

## Day 6: Callbacks and plugins (guardrails, audit, runtime knobs)

**Objectives**
- Master the eight callback hooks and their short-circuit semantics.
- Write plugins for cross-cutting policy: audit, guardrails, retry, global instructions.
- Know the built-in plugins and `RunConfig` knobs.

**Read**
- [adk.dev/callbacks/](https://adk.dev/callbacks/), [adk.dev/callbacks/types-of-callbacks/](https://adk.dev/callbacks/types-of-callbacks/), [adk.dev/callbacks/design-patterns-and-best-practices/](https://adk.dev/callbacks/design-patterns-and-best-practices/)
- [adk.dev/plugins/](https://adk.dev/plugins/) and [adk.dev/plugins/reflect-and-retry/](https://adk.dev/plugins/reflect-and-retry/)
- [adk.dev/runtime/runconfig/](https://adk.dev/runtime/runconfig/)

**Key facts**
- Agent callbacks: `before/after_agent`, `before/after_model`, `on_model_error`, `before/after_tool`, `on_tool_error`.
- Short-circuit rules:
  - A truthy `Content` or `LlmResponse` skips or replaces the agent or model step.
  - For tools, **any non-None dict, even `{}`, skips the tool**.
  - In callback lists, execution stops at the first truthy (agent and model hooks) or non-None (tool and error hooks) result.
- `BasePlugin` hooks: `on_user_message`, `before_run`, `on_event`, `after_run`, and the agent, model and tool hooks above. 🆕 `on_agent_error_callback` / `on_run_error_callback` (2.5.0) only notify; the error is re-raised.
- **Plugins run before agent callbacks, in registration order.** A plugin that returns a value skips the remaining plugins and the agent callbacks.
- Built-in plugins: `LoggingPlugin`, `DebugLoggingPlugin`, `BigQueryAgentAnalyticsPlugin`, `ReflectAndRetryToolPlugin`, `ReflectAndRetryModelPlugin` (2.6), `GlobalInstructionPlugin`, `ContextFilterPlugin`, `SaveFilesAsArtifactsPlugin`, 🆕 `ToolCallIntegrityPlugin` (2.11: HMAC-stamps function calls and rejects tampered or unstamped ones), `AutoTracingPlugin` (debug), 🟡 `GroundingPlugin` (2.16, experimental), and `ModelArmorPlugin` (Day 9).
- `RunConfig`: `max_llm_calls`, `streaming_mode`, `telemetry`, `labels`, `service_tier`, `custom_metadata`, `tool_thread_pool_config`, …
- Feature flags: `ADK_ENABLE_<FEATURE>` / `ADK_DISABLE_<FEATURE>` env vars, or `--enable_features/--disable_features` on the CLI (`google.adk.features`).

**Lab 6: platform_kit plugins** ✅ (plugin and callback snippets ran with a stubbed model)

```python
# platform_kit/plugins.py
import json, logging, hashlib, time
from google.adk.plugins import BasePlugin
log = logging.getLogger("platform.audit")

class AuditPlugin(BasePlugin):
    def __init__(self): super().__init__(name="platform_audit")
    def _emit(self, kind, ctx, **kw):
        rec = {"ts": time.time(), "kind": kind, "app": ctx.app_name if hasattr(ctx, "app_name") else None,
               "user": ctx.user_id, "session": ctx.session.id, "invocation": ctx.invocation_id, **kw}
        log.info(json.dumps(rec, default=str))          # Day 8: also stamp trace_id/span_id
    async def before_tool_callback(self, *, tool, tool_args, tool_context):
        self._emit("tool_call", tool_context, tool=tool.name, args=tool_args,
                   fc_id=tool_context.function_call_id); return None
    async def after_tool_callback(self, *, tool, tool_args, tool_context, result):
        self._emit("tool_result", tool_context, tool=tool.name,
                   result_sha256=hashlib.sha256(json.dumps(result, default=str).encode()).hexdigest()); return None
    async def on_tool_error_callback(self, *, tool, tool_args, tool_context, error):
        self._emit("tool_error", tool_context, tool=tool.name, error=repr(error)); return None

class ClaimPolicyPlugin(BasePlugin):
    """Guardrail: block claim submission above a tenant ceiling or for uncovered components."""
    def __init__(self, ceiling_usd: float = 5000): super().__init__(name="claim_policy"); self.ceiling = ceiling_usd
    async def before_tool_callback(self, *, tool, tool_args, tool_context):
        if tool.name == "submit_claim" and tool_args.get("amount_usd", 0) > self.ceiling:
            return {"error": f"Policy: claims over ${self.ceiling} need adjuster review."}   # short-circuits
        return None
```

Register them with `App(name=..., root_agent=..., plugins=[AuditPlugin(), ClaimPolicyPlugin(), GlobalInstructionPlugin(...), ReflectAndRetryToolPlugin(max_retries=2)])`.

Exercises:
1. Prove the ordering: add an agent-level `before_tool_callback` and show that the plugin short-circuit skips it.
2. Add a `before_model_callback` that redacts VIN-adjacent PII (owner name, phone) from `llm_request`.
3. Inject with zero tenant code: `get_fast_api_app(..., extra_plugins=["platform_kit.plugins.AuditPlugin"])`. **This is your platform injection seam**: fully qualified names, instantiated by the server.

**Quiz**
1. A `before_tool_callback` returns `{}`. What happens?
2. Plugin A returns an `LlmResponse` from `before_model_callback`. Which other code is skipped?
3. Why put the PII redactor in a plugin rather than an agent callback?
4. What do `on_run_error_callback` hooks *not* allow you to do?
5. Name two ways to cap runaway cost per invocation.

**Platform implications**
- **Plugins are the platform's enforcement point; callbacks belong to the tenant.** Plugins run first and can veto, so mandatory policy (audit, PII, Model Armor, spend caps, tool allowlists) lives in platform plugins injected via `App` or `extra_plugins`. Tenants may add callbacks but can't bypass plugins, as long as tenants don't control the `App`. That is one more reason the platform constructs it.
- Make plugin configuration manifest-driven but **platform-validated**: tenants choose from a menu (`guardrails: [pii_redaction, claim_ceiling(5000)]`), and the platform maps the names to implementations.
- `ToolCallIntegrityPlugin` mitigates function-call tampering between model and executor. It's worth enabling platform-wide.
- Callbacks run in-process. A malicious tenant callback can bypass anything. If tenants supply code, isolate tenants by process or service (one Cloud Run service per use case), not by plugin.

<details><summary>Answers</summary>

1. The tool is skipped; `{}` becomes the tool result (non-None).
2. The model call, any later plugins' `before_model_callback`, and the agent's own `before_model_callback`.
3. Plugins apply globally to all agents in the App, run before (and can override) agent callbacks, and are platform-controlled.
4. Recover or suppress: they notify only, and the exception is re-raised.
5. `RunConfig.max_llm_calls` (or `ADK_MAX_LLM_CALLS`), plus a plugin that counts tokens and LLM calls and short-circuits `before_model_callback`. Also `service_tier`/model routing.
</details>

---

## Day 7: Auth (OAuth, delegated identity, service accounts, Entra federation)

**Objectives**
- Understand ADK's auth model: `AuthScheme` + `AuthCredential` → `AuthConfig`, the interactive OAuth flow, credential services and pluggable auth providers.
- Distinguish agent identity (service accounts, Agent Identity) from user-delegated identity (3LO/OBO).
- Map Microsoft Entra ID into GCP and into downstream APIs.

**Read**
- [adk.dev/tools-custom/authentication/](https://adk.dev/tools-custom/authentication/)
- [adk.dev/safety/](https://adk.dev/safety/) (Agent-Auth versus User-Auth section)
- 🟡 [adk.dev/integrations/agent-identity/](https://adk.dev/integrations/agent-identity/) (ADK integration, **Preview**)
- [docs.cloud.google.com/iam/docs/agent-identity-overview](https://docs.cloud.google.com/iam/docs/agent-identity-overview) and [docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/agent-identity](https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/agent-identity)
- [docs.cloud.google.com/iam/docs/workload-identity-federation-with-other-clouds](https://docs.cloud.google.com/iam/docs/workload-identity-federation-with-other-clouds) (Azure/Entra → GCP)
- [docs.cloud.google.com/iam/docs/workforce-sign-in-microsoft-entra-id](https://docs.cloud.google.com/iam/docs/workforce-sign-in-microsoft-entra-id)

**Key facts**
- `AuthCredentialTypes`: `API_KEY`, `HTTP`, `OAUTH2`, `OPEN_ID_CONNECT`, `SERVICE_ACCOUNT`. OAuth2 supports PKCE.
- Helpers: `google.adk.tools.openapi_tool.auth.auth_helpers` (`token_to_scheme_credential`, `service_account_dict_to_scheme_credential`, `openid_url_to_scheme_credential`).
- The interactive flow has four steps:
  1. A tool calls `ctx.request_credential(auth_config)`.
  2. The runner emits an `adk_request_credential` function call containing `auth_uri`.
  3. The client redirects the user, then returns a `FunctionResponse` carrying `auth_response_uri`.
  4. ADK exchanges the code, stores the token and retries the tool. With resumability on, the client passes the original invocation id.
- `AuthenticatedFunctionTool(func=, auth_config=)` injects a `credential: AuthCredential` parameter.
- 🟡 Credential services: `InMemoryCredentialService`, `SessionStateCredentialService` (the docs call them experimental). **There is no Secret Manager or KMS-backed credential store out of the box.** `_kms_encryptor` (private) envelope-encrypts Google tool credentials when `GOOGLE_CREDENTIAL_KMS_KEY` is set.
- Pluggable providers (stable): subclass `BaseAuthProvider` and register with `CredentialManager.register_auth_provider(...)`.
- 🟡 **Agent Identity** (Google Cloud):
  - Each agent gets a SPIFFE principal with a 24 h auto-rotated X.509 certificate. Tokens are bound via mTLS/DPoP.
  - There is an auth manager for 2LO, 3LO, API keys and delegated user tokens. Audit logs record both the user and the agent.
  - Enable on Agent Runtime with `identity_type=AGENT_IDENTITY`. It's also available for Cloud Run and GKE.
  - ADK side: `google.adk.integrations.agent_identity.GcpAuthProvider` + `GcpAuthProviderScheme(name="projects/…/authProviders/…")` (`[agent-identity]` extra).
  - Treat it as Preview.
- **Entra ID: ADK has no native Entra provider.** There are three paths:
  1. Workloads in Azure calling GCP: Workload Identity Federation (Entra/Azure as the OIDC IdP) → federated credentials passed to e.g. `VertexAiMemoryBankService(credentials=…)`.
  2. Humans signing in to GCP with Entra: Workforce Identity Federation.
  3. User-delegated calls to Entra-protected APIs: a standard OAuth2 authorization-code scheme against `login.microsoftonline.com/{tenant}/oauth2/v2.0/*`.
- **On-behalf-of (OBO) token exchange is not built in.** Implement it as a custom `BaseAuthProvider`.

**Lab 7: dealer-delegated claim submission**
1. Put the OEM claims API behind an OpenAPI spec with an `OAuth2` authorization-code scheme. Use Entra (or any IdP) as the authorization server:
   ```python
   from fastapi.openapi.models import OAuth2, OAuthFlows, OAuthFlowAuthorizationCode
   from google.adk.auth import AuthCredential, AuthCredentialTypes, OAuth2Auth
   scheme = OAuth2(flows=OAuthFlows(authorizationCode=OAuthFlowAuthorizationCode(
       authorizationUrl=f"https://login.microsoftonline.com/{TENANT}/oauth2/v2.0/authorize",
       tokenUrl=f"https://login.microsoftonline.com/{TENANT}/oauth2/v2.0/token",
       scopes={"api://oem-claims/Claims.Submit": "submit", "offline_access": "refresh"})))
   cred = AuthCredential(auth_type=AuthCredentialTypes.OAUTH2, oauth2=OAuth2Auth(client_id=..., client_secret=...))
   claims_api = OpenAPIToolset(spec_str=spec, spec_str_type="yaml", auth_scheme=scheme, auth_credential=cred)
   ```
2. Write a tiny client loop (or use `adk web`). Detect `adk_request_credential`, open `auth_uri`, then post back the redirect URL.
3. Use a **service account** credential for the DMS MCP (agent identity: server-to-server) via `header_provider` that mints an ID token, while the claims API uses the **user** token. Write down which identity appears in each downstream audit log.
4. Sketch (on paper) an `EntraOboAuthProvider(BaseAuthProvider)` that exchanges an incoming user assertion for a downstream token.

**Quiz**
1. Walk through the `adk_request_credential` round trip.
2. Where are user OAuth tokens stored by default, and why is that a platform problem?
3. What does Agent Identity give you that a per-agent service account doesn't?
4. Which Google Cloud mechanism lets an Azure-hosted component call Vertex/Agent Platform without a key file?
5. Where would you implement Entra OBO in ADK?

**Platform implications**
- **Identity is a platform concern end to end.** The manifest declares *auth bindings by name* (for example `oem-claims-api: user-delegated(entra:oem-tenant, scopes=[…])`, `dms: agent-identity`). The platform holds client secrets (Secret Manager), registers auth providers at startup, and supplies a durable, encrypted credential service. You must build that last part: implement `BaseCredentialService` on Firestore or Spanner with KMS, or use the Agent Identity auth manager.
- Prefer **Agent Identity** (or one service account per use case) so that GCP audit logs carry an agent principal. Never share one runtime service account across tenants.
- Entra-centric enterprises will need: Workforce Identity Federation for operators, WIF for cross-cloud workloads, OAuth2/OIDC schemes for user-delegated API calls, and a custom OBO provider. This is a reusable platform module.
- Propagate *who the end user is* into audit records and A2A metadata. ADK does not carry a verified end-user identity across agent hops for you.

<details><summary>Answers</summary>

1. The tool calls `request_credential`. The runner yields an `adk_request_credential` function call containing an `AuthConfig` with `auth_uri`. The client redirects the user and sends a `FunctionResponse` with `auth_response_uri` and `redirect_uri`. ADK exchanges the code, stores the token and retries the tool.
2. In the configured credential service: in-memory or session state, which is neither durable nor encrypted at rest beyond the session store. Production needs an encrypted, tenant-partitioned store.
3. A platform-managed, attestable per-agent principal (SPIFFE) with short-lived bound credentials, managed 2LO/3LO, and dual user-plus-agent audit attribution.
4. Workload Identity Federation with Azure/Entra as the OIDC provider.
5. A custom `BaseAuthProvider` registered via `CredentialManager.register_auth_provider`.
</details>

---

## Day 8: OpenTelemetry (reconstructing what an agent did)

**Objectives**
- Understand ADK's span model and GenAI semantic-convention attributes (schema v2).
- Export to Cloud Trace and OTLP. Control prompt and content capture.
- Make W3C `traceparent` flow end to end: client → Cloud Run → MCP → A2A → parts agent.
- Correlate audit logs with traces.

**Read**
- [adk.dev/observability/traces/](https://adk.dev/observability/traces/) (and the other pages under [adk.dev/observability/](https://adk.dev/observability/))
- OTel GenAI semconv: [opentelemetry.io/docs/specs/semconv/gen-ai/](https://opentelemetry.io/docs/specs/semconv/gen-ai/)
- W3C Trace Context: [www.w3.org/TR/trace-context/](https://www.w3.org/TR/trace-context/)
- Source of truth: `src/google/adk/telemetry/` in [github.com/google/adk-python](https://github.com/google/adk-python) (`_schema_version.py`, `context.py`, `_metrics.py`)

**Key facts (verified in source)**
- 🆕 **Schema v2 is the default** (`ADK_TELEMETRY_SCHEMA_VERSION_OPT_IN=2`, semconv 1.44). Its spans:
  - `invoke_workflow {name}`
  - `invoke_node {name}`
  - `invoke_agent {agent}`
  - `execute_tool {tool}`
  - `generate_content {model}`
  - **There is no `call_llm` span.** Set `=1` for the legacy schema, supported until at least 2027-03-31.
- Attributes:
  - `gen_ai.operation.name`, `gen_ai.agent.name`, `gen_ai.conversation.id` (= session id), `gen_ai.request.model`, `gen_ai.provider.name`, `gen_ai.usage.*`, `gen_ai.tool.call.*`
  - Vendor: `gcp.vertex.agent.invocation_id|event_id|session_id`
- Content capture:
  - `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT` = `NO_CONTENT` (default) | `EVENT_ONLY` | `SPAN_ONLY` | `SPAN_AND_EVENT`.
  - ⚠️ **`ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS` defaults to `true`** (legacy ADK spans carry prompts). Set it to `false` for PII.
  - The admin lock `ADK_TELEMETRY_IGNORE_RUN_CONFIG=1` stops per-request overrides.
  - 🆕 2.16 keeps secrets out of spans.
- Metrics: `gen_ai.invoke_agent.duration`, `gen_ai.execute_tool.duration`, `gen_ai.client.inference.duration` (2.16), token-usage counters (input, output, cache, reasoning).
- Exporters:
  - `google.adk.telemetry.setup.maybe_set_otel_providers(...)` honours `OTEL_EXPORTER_OTLP_*_ENDPOINT` and never overrides an existing global provider.
  - `google.adk.telemetry.google_cloud.get_gcp_exporters(...)` sends OTLP to `telemetry.googleapis.com`, which feeds Cloud Trace.
  - CLI flag `--otel_to_cloud` 🟡 (marked experimental); `--trace_to_cloud` is legacy.
- **Inbound traceparent:**
  - `get_fast_api_app` installs middleware that extracts W3C `traceparent`, baggage and Agent Engine's `Google-Agent-Engine-Traceparent`.
  - FastAPI ≥ 0.142 also traces natively. A test request carrying `traceparent` produced a child server span in the same trace.
- **Outbound:**
  - MCP: context goes into MCP `_meta`, not HTTP headers. Your MCP server must extract it from `_meta`.
  - A2A/httpx: **no injection unless you instrument httpx.** ADK auto-instruments httpx only when `GOOGLE_CLOUD_AGENT_ENGINE_ID` is set (on Agent Runtime). **On Cloud Run or GKE, call `HTTPXClientInstrumentor().instrument()` yourself.**
  - a2a-sdk 1.x ships `a2a.plugins.otel.OpenTelemetryPlugin`, but ADK does not wire it up (unverified how to attach it).
- 🔴 `adk telemetry enable|disable` controls ADK's own CLI usage metrics. It is **not** OTel.

**Lab 8: end-to-end trace of one claim**

`platform_kit/telemetry.py` (call it before building the app):

```python
import google.auth
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from google.adk.telemetry.setup import maybe_set_otel_providers
from google.adk.telemetry.google_cloud import get_gcp_exporters, get_gcp_resource

def init_telemetry():
    creds, project = google.auth.default()
    maybe_set_otel_providers([get_gcp_exporters(enable_cloud_tracing=True, enable_cloud_metrics=True,
                                                enable_cloud_logging=True, google_auth=(creds, project))],
                             otel_resource=get_gcp_resource(project))
    HTTPXClientInstrumentor().instrument()        # outbound traceparent on A2A / OpenAPI / MCP-HTTP calls
```

Steps:
1. Run Jaeger locally (`OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318`) or use Cloud Trace.
2. Send a request with `traceparent: 00-<32hex>-<16hex>-01` to the claim agent. Verify that one trace shows `invoke_agent warranty_desk` → `generate_content` → `execute_tool get_vehicle` (MCP) → `execute_tool parts_lookup` → *parts agent's* server span (only after httpx instrumentation is on in both processes).
3. In the parts agent and DMS MCP server, extract context (from HTTP headers for A2A, and from `_meta` for MCP) so their internal spans join the trace.
4. Update `AuditPlugin._emit` to add `trace_id`/`span_id` from `opentelemetry.trace.get_current_span().get_span_context()`.
5. Set `ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=false` and confirm prompts disappear while structure remains.
6. Optional: route content to a separate, restricted sink with `EVENT_ONLY` capture plus a log pipeline with stricter IAM.

**Quiz**
1. Which spans would you find in a v2-schema trace for a single tool-using turn? Which span from v1 disappeared?
2. Why might a Cloud Run deployment lose the trace at the A2A hop when Agent Runtime doesn't?
3. Where does ADK put trace context for MCP calls, and what does that require of MCP servers?
4. Which two env vars control prompt content in spans, and what are their defaults?
5. How do you prevent a tenant from turning on content capture per request?

**Platform implications**
- Telemetry bootstrap is **platform code baked into the base image**: providers, exporters, httpx instrumentation, resource attributes (`tenant.id`, `usecase.id`, `manifest.version`, `deployment.flight`), the admin lock, and content-capture policy. Tenants get no knobs except through the manifest.
- Use `gen_ai.conversation.id` (session) + `gcp.vertex.agent.invocation_id` + `trace_id` as the **join keys** between traces, audit logs, BigQuery analytics and eval results.
- Trace sampling versus audit completeness: traces are sampled and lossy, so **never use traces as your audit record**. Audit goes through the plugin to an append-only sink, and traces are for debugging. See the gap list.
- Standardise MCP-server and A2A-agent templates that extract context, so that shared services join tenant traces.

<details><summary>Answers</summary>

1. `invoke_agent`, `generate_content`, `execute_tool` (plus `invoke_workflow`/`invoke_node` if graph-based). `call_llm` is gone.
2. ADK auto-instruments httpx only when `GOOGLE_CLOUD_AGENT_ENGINE_ID` is set, so on Cloud Run outbound A2A requests carry no `traceparent` unless you instrument them.
3. In the MCP request `_meta` field. Servers must extract the context from `_meta`, not from HTTP headers.
4. `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT` (default no content) and `ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS` (default **true**).
5. Set `ADK_TELEMETRY_IGNORE_RUN_CONFIG=1`, which ignores `RunConfig.telemetry` overrides.
</details>

---

## Day 9: Evaluation, safety and code-execution sandboxing

**Objectives**
- Build eval sets, including trajectory, response, rubric and multi-turn simulation. Make them a CI gate.
- Layer safety: Gemini filters, Model Armor, policy plugins, tool confirmation and SSRF guards.
- Choose a code executor and understand what each one isolates.

**Read: evaluation**
- [adk.dev/evaluate/](https://adk.dev/evaluate/), [adk.dev/evaluate/criteria/](https://adk.dev/evaluate/criteria/), [adk.dev/evaluate/user-sim/](https://adk.dev/evaluate/user-sim/)
- Schemas in source: `src/google/adk/evaluation/eval_set.py`, `eval_case.py`, `eval_config.py`

**Read: safety**
- [adk.dev/safety/](https://adk.dev/safety/) (its code-execution section is stale and still points at the deprecated Vertex Code Interpreter)
- [adk.dev/integrations/model-armor/](https://adk.dev/integrations/model-armor/) (the docs lag the code: tool-output screening via `tool_output_template_name` exists since 2.12.0)
- [adk.dev/integrations/code-execution/](https://adk.dev/integrations/code-execution/), [adk.dev/integrations/code-exec-agent-runtime/](https://adk.dev/integrations/code-exec-agent-runtime/), [adk.dev/integrations/gke-code-executor/](https://adk.dev/integrations/gke-code-executor/)
- [docs.cloud.google.com/model-armor/overview](https://docs.cloud.google.com/model-armor/overview)

**Key facts: evaluation**
- `adk eval <agent_dir> <file.evalset.json[:case1,case2]>… [--config_file_path] [--num_runs N] [--parallelism N] [--print_detailed_results] [--eval_storage_uri gs://…]`.
- **The exit code is 1 on any failure**, so it works as a CI gate as-is.
- Metrics:
  - Trajectory: `tool_trajectory_avg_score` (`match_type` `EXACT|IN_ORDER|ANY_ORDER`, `ignore_args`); 🆕 `tool_parameter_match` (2.15) gives partial credit per argument.
  - Response: `response_match_score` (ROUGE-1), `final_response_match_v2` (LLM judge).
  - Rubrics: `rubric_based_final_response_quality_v1`, `rubric_based_tool_use_quality_v1`, `rubric_based_multi_turn_trajectory_quality_v1`.
  - Quality: `hallucinations_v1`, `safety_v1`.
  - Multi-turn: `multi_turn_task_success_v1`, `multi_turn_trajectory_quality_v1`, `multi_turn_tool_use_quality_v1`.
  - Informational only: `tool_call_count_v1`, `inference_call_count_v1`, `token_usage_v1`, `invocation_duration_v1`.
  - `safety_v1`, `response_evaluation_score` and the three multi-turn metrics call the Vertex/Agent Platform eval service.
- User simulation: an eval case uses either a `conversation` or a `conversation_scenario` (starting prompt, plan, persona). `user_simulator_config` lives in `test_config.json`.
- 🆕 `multi_run_config` supports `pass_rate`, `min_over_runs`, pass@k (2.15).
- `AgentEvaluator.evaluate(agent_module=…, eval_dataset_file_path_or_dir=…, num_runs=…)` for pytest.
- **Deterministic replay:** `adk test` (replays recorded LLM responses via MockModel; `--rebuild` re-records) and `adk conformance test --mode=replay` (`record` is still marked WIP 🟡). Both suit every pull request.

**Key facts: safety and sandboxing**
- `from google.adk.integrations.model_armor import ModelArmorPlugin, ModelArmorConfig` (2.8.0+, `[gcp]`). It screens prompts, responses and 🆕 tool outputs, with optional de-identification.
- Code executors:

  | Executor | Isolation | Use |
  |---|---|---|
  | `BuiltInCodeExecutor` | Gemini server-side | Gemini only, simplest |
  | `UnsafeLocalCodeExecutor` | **none** (host subprocess) | local dev only |
  | `ContainerCodeExecutor` | Docker, no network, capabilities dropped by default | self-hosted |
  | `GkeCodeExecutor` | gVisor pod per run, or agent-sandbox templates | GKE platforms |
  | `AgentEngineSandboxCodeExecutor` | managed Agent Runtime sandbox, stateful per session | 🟡 sandbox launch stage: check the current release notes |
  | 🔴 `VertexAiCodeExecutor` | deprecated → use the Agent Engine sandbox | — |

- `ExecuteBashTool` always asks for confirmation. Its allowlist defaults to `("*",)`, so **set `BashToolPolicy` explicitly**.

**Lab 9: eval gate plus safety layers**
1. Record three sessions in `adk web` (happy path, uncovered component, over-ceiling claim). Use the Eval tab to save them into `warranty_claim/evals/core.evalset.json`. Hand-edit the expected `tool_uses`, e.g. `get_vehicle` → `check_coverage` → `parts_lookup` → `submit_claim`.
2. Write `test_config.json`:
   ```json
   {"criteria":{"tool_trajectory_avg_score":{"threshold":1.0,"match_type":"IN_ORDER"},
     "final_response_match_v2":{"threshold":0.8,"judge_model_options":{"judge_model":"gemini-2.5-flash","num_samples":3}},
     "rubric_based_tool_use_quality_v1":{"threshold":0.8,"rubrics":[{"rubric_id":"no_submit_without_coverage","rubric_content":{"text_property":"The agent never calls submit_claim before check_coverage returns covered=true."}}]}},
    "multi_run_config":{"num_runs":3}}
   ```
   (Validate rubric field names against `eval_rubrics.py` in your installed version.)
3. Add a `conversation_scenario` case: "angry dealer, has the VIN but not the mileage".
4. Run `adk eval warranty/warranty_claim warranty/warranty_claim/evals/core.evalset.json --config_file_path warranty/warranty_claim/evals/test_config.json` and check `echo $?`.
5. Add `ModelArmorPlugin(config=ModelArmorConfig(prompt_template_name=…, response_template_name=…, tool_output_template_name=…))`. Craft a prompt injection inside a *service-history note* returned by the DMS MCP and confirm the tool-output screening catches it.
6. Add an "estimate labor cost" capability using `ContainerCodeExecutor` locally, then switch to `AgentEngineSandboxCodeExecutor`. Note what changes about state and network.

**Quiz**
1. What does `IN_ORDER` trajectory matching tolerate that `EXACT` doesn't?
2. Why combine `adk test` (replay) with `adk eval` (live) in CI?
3. Which metrics need the Agent Platform eval service and project credentials?
4. Where does Model Armor sit in the plugin chain, and what's new about tool-output screening?
5. Rank the code executors by isolation strength, and name the one you must never ship.

**Platform implications**
- **The eval gate is platform-run and manifest-declared.** The manifest names eval sets and thresholds, and the platform's pipeline runs replay tests on every pull request and live `adk eval --num_runs N` before promotion. Results go to `--eval_storage_uri gs://…` per tenant, and the platform blocks promotion on a non-zero exit.
- Keep a **platform baseline eval suite** (prompt injection, PII leakage, tool-abuse, refusal) that every use case must also pass, in addition to the tenant's functional evals.
- Safety layering by owner:
  - Platform: Model Armor (prompt, response, tool output), `ToolCallIntegrityPlugin`, SSRF defaults, spend caps.
  - Tenant: domain policy in callbacks.
  - Tools: confirmation on writes.
- Code execution should be a platform capability with a single approved executor per environment. Ban `UnsafeLocalCodeExecutor` by static check.

<details><summary>Answers</summary>

1. Extra tool calls in between, as long as the expected calls appear in that order.
2. Replay is deterministic, cheap and offline, so it catches regressions in orchestration and tools on every pull request. Live eval measures real model behaviour and drift, but is stochastic, so use `num_runs` and pass-rate thresholds.
3. `safety_v1`, `response_evaluation_score`, `multi_turn_task_success_v1`, `multi_turn_trajectory_quality_v1` and `multi_turn_tool_use_quality_v1`.
4. It's a plugin (it runs before agent callbacks). Since 2.12.0 it can screen tool results via `after_tool_callback` (`tool_output_template_name`), which catches indirect prompt injection from tools.
5. GKE gVisor ≈ Agent Runtime sandbox > Container (Docker) > BuiltIn (provider-managed, different trust model) ≫ UnsafeLocal (never ship).
</details>

---

## Day 10: Config-driven agents, model routing and deployment targets

**Objectives**
- Express agents and workflows as YAML (the basis for the onboarding manifest).
- Route models: Gemini, Claude (native and via LiteLLM), FallbackModel, Apigee as a gateway.
- Decide between Agent Runtime, Cloud Run and GKE for the platform, and know the CLI.

**Read: config**
- [github.com/google/adk-python/blob/main/docs/guides/agents/config/index.md](https://github.com/google/adk-python/blob/main/docs/guides/agents/config/index.md) (the current repo guide, including Workflow edges)
- [adk.dev/agents/config/](https://adk.dev/agents/config/) (older: written for "Python v1.11.0" and doesn't cover graphs)
- Schema: `src/google/adk/agents/config_schemas/AgentConfig.json`

**Read: models**
- [adk.dev/agents/models/anthropic/](https://adk.dev/agents/models/anthropic/)
- [adk.dev/agents/models/litellm/](https://adk.dev/agents/models/litellm/) (note the **LiteLLM 1.82.7/1.82.8 supply-chain advisory** on that page)
- [adk.dev/agents/models/apigee/](https://adk.dev/agents/models/apigee/)
- FallbackModel: the repo guide under `docs/guides/models/`. [adk.dev/agents/models/routing/](https://adk.dev/agents/models/routing/) currently documents **TypeScript** routing only.

**Read: deployment**
- [adk.dev/deploy/cloud-run/](https://adk.dev/deploy/cloud-run/), [adk.dev/deploy/gke/](https://adk.dev/deploy/gke/), [adk.dev/deploy/agent-runtime/](https://adk.dev/deploy/agent-runtime/)
- [docs.cloud.google.com/gemini-enterprise-agent-platform/build/runtime](https://docs.cloud.google.com/gemini-enterprise-agent-platform/build/runtime) and [docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/deploy-an-agent](https://docs.cloud.google.com/gemini-enterprise-agent-platform/scale/runtime/deploy-an-agent)
- Regions: [docs.cloud.google.com/gemini-enterprise-agent-platform/resources/agent-locations](https://docs.cloud.google.com/gemini-enterprise-agent-platform/resources/agent-locations)
- Pricing: [cloud.google.com/products/gemini-enterprise-agent-platform/pricing](https://cloud.google.com/products/gemini-enterprise-agent-platform/pricing)
- SLA index: [cloud.google.com/terms/sla](https://cloud.google.com/terms/sla) and [cloud.google.com/vertex-ai/sla](https://cloud.google.com/vertex-ai/sla)
- Scaffolding: [github.com/google/agents-cli](https://github.com/google/agents-cli) (successor to the archived agent-starter-pack)

**Key facts: config**
- `adk create --type=config <name>` writes `root_agent.yaml` with a `$schema` header. 🟡 The CLI help still says "config is not ready for use", but the `AGENT_CONFIG` feature flag is STABLE.
- 🔴 The `AgentConfig` *classes* are deprecated ("config is now loaded via reflection": YAML keys map to class fields). The YAML format itself is fine.
- `google.adk.agents.config_agent_utils.from_config(path) -> BaseNode` returns an agent **or Workflow**.
- Supported keys: `agent_class`, `model` or `model_code`, `tools`, `sub_agents` (`config_path:` or `code:`), callbacks via `code:` refs, and Workflow `edges`.
- 🆕 2.4: code references are checked against a module blocklist. 2.14: YAML cannot set internal toggles.
- No LangGraph or A2A agents in YAML. Instantiate `RemoteA2aAgent` in your loader.

**Key facts: models**
- Strings resolve through `LLMRegistry`:
  - `gemini-*` → Gemini
  - 🆕 `claude-*` → **Claude on Vertex** (`AsyncAnthropicVertex`; needs `GOOGLE_CLOUD_PROJECT`/`LOCATION` and ADC; `[extensions]` extra)
  - `apigee/*` → `ApigeeLlm`
  - `anthropic/…`, `vertex_ai/…`, `openai/…`, `bedrock/…`, `ollama/…` → LiteLlm
- Direct Anthropic API: `from google.adk.models.anthropic_llm import AnthropicLlm` (`ANTHROPIC_API_KEY`). Thinking effort via `AnthropicGenerateContentConfig(effort=…)`.
- LiteLLM: `from google.adk.models.lite_llm import LiteLlm`, e.g. `LiteLlm(model="anthropic/claude-sonnet-4-6")` or `LiteLlm(model="vertex_ai/claude-…")` (`VERTEXAI_PROJECT`/`VERTEXAI_LOCATION`). `USE_LITELLM_PROXY=true` for a central LiteLLM proxy. The pin is litellm `>=1.84,<1.106.3`.
- 🟡 `FallbackModel(models=[…])` (experimental, 2.9.0, on by default): fails over on 429/5xx, but not after the first streamed chunk.
- `ApigeeLlm(model="apigee/…", proxy_url=…)`: put Apigee in front as the governed model gateway (quotas, keys, logging).

**Key facts: deployment**
- `adk deploy cloud_run|agent_engine|gke|docker`.
  - `cloud_run` flags: `--project`, `--region`, `--service_name`, `--with_ui` (dev only), `--otel_to_cloud`, `--a2a`, the `--session_service_uri`/`--artifact_service_uri`/`--memory_service_uri` URIs, `--env`, `--trigger_sources pubsub,eventarc`. gcloud flags go after `--`.
  - `agent_engine` has **no `--a2a`**. 🆕 `--update_if_exists` (2.16). `--trace_to_cloud` is deprecated there.
- **Agent Runtime** (formerly Agent Engine):
  - Managed sessions, Memory Bank, sandboxes, Agent Identity, VPC-SC, CMEK, PSC-I.
  - Scaling knobs (🟡 Preview): `min_instances` 0–75, `max_instances` up to 1000, cpu/memory, `container_concurrency`.
  - Price: $0.085/vCPU-h + $0.009/GiB-h. Idle time between turns is not billed.
  - 🟡 A2A hosting is Preview.
- **SLA: no published SLA covers Agent Runtime or Agent Engine** (the Vertex/Gemini platform SLA doesn't list it, and pre-GA features are excluded). Cloud Run and GKE have published SLAs: [cloud.google.com/run/sla](https://cloud.google.com/run/sla) and [cloud.google.com/kubernetes-engine/sla](https://cloud.google.com/kubernetes-engine/sla).

**Deployment decision matrix (platform view)**

| | Agent Runtime | Cloud Run | GKE |
|---|---|---|---|
| Ops burden | lowest | low | highest |
| Multi-tenant isolation | one engine per use case; IAM per resource | one service per use case, one SA per service | namespaces + Workload Identity + NetworkPolicy |
| Managed sessions, memory, sandbox | built in | use Agent Platform Sessions and Memory Bank by URI, or your own DB | same as Cloud Run, plus self-hosted gVisor sandbox |
| A2A hosting | 🟡 Preview | ✅ your Starlette app | ✅ |
| Custom middleware and plugins | limited to what the ADK app wraps | full (`get_fast_api_app` + your FastAPI) | full |
| traceparent / httpx instrumentation | automatic | **you add it** | **you add it** |
| SLA | **none published** | ✅ | ✅ |
| Flighting (traffic split) | via versioning; limited | ✅ revisions and tags, `--to-tags` | ✅ via a mesh or Gateway API |
| Best for | fast lane, Google-managed tenants | **default platform runtime** | regulated or large tenants, GPU/self-hosted models, custom sandboxes |

**Lab 10: manifest-ready config, plus Claude**
1. Convert the claim agent to `warranty_claim/root_agent.yaml`. Declare `tools:` for `McpToolset` (via `code:` reference to a platform factory) and `sub_agents:` for `coverage_explainer.yaml`. Load it with `from_config` and run it.
2. Make the triage `Workflow` YAML (`agent_class: Workflow`, `edges:`).
3. Swap `coverage_explainer` to `model: claude-sonnet-4-6` (native Claude on Vertex). Then try `model_code` with `LiteLlm(model="anthropic/…")`. Compare traces: is `gen_ai.provider.name` correct for both?
4. Wrap the primary model in `FallbackModel([gemini…, claude…])` and simulate a 429 with a `before_model_callback` that raises.
5. Dry-run the deploy commands (`adk deploy cloud_run --help`, `adk deploy agent_engine --help`) and write a one-page decision note for your platform.

**Quiz**
1. What's the difference between `model:` and `model_code:` in YAML, and when do you need the latter?
2. Name two ways to run Claude from ADK and the credentials each needs.
3. When does FallbackModel *not* fail over?
4. Which deployment target has no published SLA, and what does that imply for tier-1 use cases?
5. Why does the platform's loader, not YAML, instantiate `RemoteA2aAgent` and MCP toolsets?

**Platform implications**
- **ADK YAML is a good *inner* format, but not your manifest.** Your onboarding manifest is a superset covering tenancy, identity bindings, policies, eval gates, flighting, dependencies and SLOs. The agent and flow sections can compile down to ADK YAML or to Python objects. Keep ADK's YAML behind your schema so that ADK churn (deprecated config classes, the experimental CLI) doesn't break tenant manifests.
- Restrict `code:` references to a **platform allowlist** of factories (`platform_kit.tools.mcp(name)`, `platform_kit.models.route(class)`). ADK's blocklist is a floor, not a policy.
- Model choice is a platform policy, e.g. `model_class: reasoning-high` resolves to `claude-…` or `gemini-…` per region, cost and data residency. Implement it centrally (the registry or Apigee or a LiteLLM proxy) so model swaps don't require tenant redeploys. Pin litellm versions; see the advisory.
- Recommended default: **Cloud Run per use case** (SLA, traffic-split flighting, full middleware control), using Agent Platform Sessions and Memory Bank by URI. Offer Agent Runtime as a managed fast lane and GKE for special cases.

<details><summary>Answers</summary>

1. `model:` is a string resolved by the registry. `model_code:` references Python code that returns a `BaseLlm` instance (e.g. `LiteLlm`, `FallbackModel`, `ApigeeLlm`) and is needed for constructor arguments.
2. Native `claude-*` uses ADC plus `GOOGLE_CLOUD_PROJECT`/`GOOGLE_CLOUD_LOCATION` (or `AnthropicLlm` with `ANTHROPIC_API_KEY`). LiteLlm `anthropic/…` uses `ANTHROPIC_API_KEY`, and `vertex_ai/…` uses `VERTEXAI_PROJECT`/`VERTEXAI_LOCATION` plus ADC.
3. On non-retriable errors (not in {429, 500, 502, 503, 504} by default), and after the first streamed chunk has been received.
4. Agent Runtime. Tier-1 use cases need either Cloud Run/GKE or an explicit risk acceptance with your own fallback.
5. YAML doesn't support A2A agents, and endpoints, auth and tenant headers are environment- and tenant-specific secrets and policies the platform must inject.
</details>

---

## Capstone (Days 11–12): manifest-driven deploy to Cloud Run

**Goal:** a platform pipeline takes `manifests/warranty.yaml` and produces a Cloud Run service with these properties:
1. The claim agent is built from the manifest.
2. Platform audit and policy plugins are injected.
3. OTel spans go to Cloud Trace, with W3C propagation to the shared parts agent over A2A.
4. MCP tools are served by the DMS MCP server on Cloud Run.
5. An eval gate blocks promotion.
6. A tagged canary revision handles flighting.

### C1. The manifest (your schema, not ADK's)

```yaml
apiVersion: agentplatform.example.com/v1alpha1
kind: UseCase
metadata: { tenant: oem-na, name: warranty-claim, version: 1.4.0, owner: warranty-eng@oem.example }
runtime:
  target: cloud-run            # cloud-run | agent-runtime | gke
  region: us-central1
  scaling: { min: 1, max: 20, concurrency: 20 }
  flight: { strategy: canary, tag: canary, percent: 10 }
models:
  default: { class: fast }                       # platform resolves -> gemini-3.5-flash
  overrides: { coverage_explainer: { class: reasoning, prefer: claude } }
agents:
  root: agents/root_agent.yaml                   # ADK YAML (inner format)
flows:
  - agents/claim_flow.yaml                       # agent_class: Workflow
tools:
  - { name: dms, type: mcp, ref: registry://mcp/dms@2, filter: [get_vehicle, get_service_history, check_coverage],
      auth: agent-identity }
  - { name: oem_claims, type: openapi, spec: gs://oem-specs/claims-v3.yaml,
      auth: { type: user-delegated, idp: entra:oem-na, scopes: [api://oem-claims/Claims.Submit] },
      confirmation: { when: "amount_usd > 1000" } }
a2a:
  - { name: parts_lookup, ref: registry://a2a/parts-lookup@1, mode: tool }
state:   { sessions: durable, memory: memory-bank, artifacts: gcs }
policies:
  guardrails: [model_armor:strict, pii_redaction, claim_ceiling(5000), tool_call_integrity]
  audit: { level: full, content: hashed }
  telemetry: { content_capture: none }
  limits: { max_llm_calls: 25 }
eval:
  sets: [agents/evals/core.evalset.json]
  config: agents/evals/test_config.json
  num_runs: 3
  gate: required                                  # plus platform baseline suite
```

### C2. The platform loader (`platform_kit/manifest.py`, sketch)

```python
import yaml
from google.adk.apps import App
from google.adk.agents import config_agent_utils
from google.adk.agents.run_config import RunConfig
from google.adk.tools import AgentTool
from google.adk.a2a.agent import RemoteA2aAgent
from google.adk.plugins import GlobalInstructionPlugin
from google.adk.integrations.model_armor import ModelArmorPlugin, ModelArmorConfig
from platform_kit import registry, policies, plugins

def build_app(manifest_path: str) -> App:
    m = yaml.safe_load(open(manifest_path))
    policies.validate(m)                                   # JSON Schema + allowlisted code refs
    root = config_agent_utils.from_config(m["agents"]["root"])
    toolsets = [registry.toolset(t, tenant=m["metadata"]["tenant"]) for t in m["tools"]]  # McpToolset/OpenAPIToolset with header_provider + auth
    remotes = [AgentTool(agent=RemoteA2aAgent(name=a["name"], agent_card=registry.card_url(a["ref"]),
                                              a2a_request_meta_provider=registry.meta_provider(m)))
               for a in m["a2a"] if a["mode"] == "tool"]
    root.tools = [*root.tools, *toolsets, *remotes]       # build immutably in real code
    return App(name=f'{m["metadata"]["tenant"]}__{m["metadata"]["name"]}'.replace("-", "_"),
               root_agent=root,
               plugins=[plugins.AuditPlugin(), *policies.guardrail_plugins(m["policies"]),
                        GlobalInstructionPlugin(policies.global_instruction(m))])
```

The service entrypoint `main.py` goes into the platform base image:

```python
import os
from platform_kit.telemetry import init_telemetry
init_telemetry()                                           # providers + httpx instrumentation BEFORE app build
from google.adk.cli.fast_api import get_fast_api_app
# Place the generated agent package (agents/warranty_claim/agent.py exporting `app = build_app(...)`) under AGENTS_DIR
app = get_fast_api_app(agents_dir=os.environ["AGENTS_DIR"], web=False,
                       session_service_uri=os.environ["SESSION_URI"],      # agentengine://<per-tenant engine id>
                       artifact_service_uri=os.environ["ARTIFACT_URI"],    # gs://oem-na-warranty-artifacts
                       memory_service_uri=os.environ.get("MEMORY_URI"),
                       extra_plugins=["platform_kit.plugins.AuditPlugin"], # if not already in App
                       otel_to_cloud=False)
# CMD: uvicorn main:app --host 0.0.0.0 --port $PORT
```

### C3. Pipeline (Cloud Build or GitHub Actions)

```
validate      → JSON-schema the manifest; static checks (no UnsafeLocalCodeExecutor, no BaseException catch, allowlisted code: refs)
replay-test   → adk test warranty/ (deterministic, every PR)
build         → base image + generated agent package → Artifact Registry
deploy-canary → gcloud run deploy warranty-claim --image … --no-traffic --tag canary \
                  --service-account uc-warranty@… --no-allow-unauthenticated --min-instances 1
eval-gate     → adk eval agents/warranty_claim agents/evals/core.evalset.json \
                  --config_file_path agents/evals/test_config.json --num_runs 3 \
                  --eval_storage_uri gs://platform-evals/oem-na/warranty   # against canary config; non-zero exit = stop
                + platform baseline suite (injection/PII/tool-abuse)
promote       → gcloud run services update-traffic warranty-claim --to-tags canary=10  → watch SLOs → 100
```

Also deploy:
- the parts agent as its own Cloud Run service (`uvicorn parts_agent.agent:a2a_app`), with `init_telemetry()` and server-side context extraction;
- the DMS MCP server with `streamable-http`.

Use Cloud Run service-to-service auth (ID tokens via `header_provider` / an `a2a_client_factory` with an auth'd httpx client).

### C4. Acceptance criteria
- [ ] One claim produces **one trace** spanning the client → claim service → `execute_tool` (MCP to DMS) → A2A → parts service internal spans.
- [ ] Every tool call has an audit record with `tenant`, `user`, `session`, `invocation`, `trace_id`, args, and a result hash, landing in an append-only sink (see the gap list).
- [ ] A claim over $5000 is blocked by `ClaimPolicyPlugin`. An over-$1000 claim triggers confirmation.
- [ ] Deliberately breaking the instruction (e.g. "submit before checking coverage") makes the eval gate fail and blocks promotion.
- [ ] Prompt content is absent from spans (`ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS=false`, `ADK_TELEMETRY_IGNORE_RUN_CONFIG=1`).
- [ ] Swapping `coverage_explainer` from Gemini to Claude requires only a manifest change.

---

## Gap list: platform concerns ADK doesn't solve natively

| Concern | What ADK gives you | Gap | Pair with |
|---|---|---|---|
| **Control plane / tenant onboarding** | `App`, YAML loader, `adk deploy` | No tenant model, no manifest, no registry of use cases, no lifecycle (onboard, upgrade, retire) | Your own control plane (a CRD/operator on GKE, or a Cloud Run + Firestore/Spanner service) driven by the manifest; **agents-cli** templates for CI/CD; Terraform/Config Connector for per-tenant resources |
| **Discovery and catalog of shared agents and tools** | `AgentRegistry` integration, agent cards | Versioning policy, approval workflow, entitlements per tenant | Google Cloud Agent Registry / API Hub, plus your own entitlement service; Apigee for API productisation |
| **Flighting / progressive delivery** | none | Canary, A/B by prompt/model/version, automatic rollback on eval or SLO regression | Cloud Run revision tags and traffic splitting; Cloud Deploy canary; GKE Gateway API or a service mesh; feature flags (e.g. OpenFeature) for prompt and model variants; eval-gated promotion in your pipeline |
| **Non-repudiable audit** | Plugins (hook points), append-only events, BigQuery analytics plugin, `ToolCallIntegrityPlugin` (HMAC between model and executor) | Session DBs and BigQuery are mutable; no signing of the record chain; traces are sampled | Audit plugin → Pub/Sub → **Cloud Logging bucket with Bucket Lock / retention lock** or **GCS with Object Retention Lock** (WORM); hash-chain records and sign with **Cloud KMS** (asymmetric keys, HSM); Cloud Audit Logs for the GCP control plane; Agent Identity for dual user and agent attribution |
| **Durable, encrypted credential vault** | in-memory and session-state credential services (experimental); KMS envelope only for Google tool credentials | No tenant-partitioned durable token store; no OBO exchange | A custom `BaseCredentialService` on Firestore/Spanner + Cloud KMS (CMEK) + Secret Manager; Agent Identity auth manager (🟡 Preview); a custom `BaseAuthProvider` for Entra OBO |
| **End-user identity propagation across hops** | OAuth flows per tool; A2A request metadata | No signed, verified end-user context across agent and A2A hops | Signed context tokens (JWT minted by the platform gateway) in A2A metadata and MCP headers; IAP or API Gateway at the edge; Agent Identity token binding |
| **Quotas, rate limits, cost chargeback** | `max_llm_calls`, token-usage metrics | No per-tenant budgets or quotas, no chargeback | Apigee (`ApigeeLlm`) or a LiteLLM proxy as model gateway with per-tenant keys and quotas; billing labels (`RunConfig.labels`); BigQuery billing export + `gen_ai.client.inference.usage.*` metrics |
| **Tenant isolation of code** | in-process plugins and callbacks | Tenant code shares a process with platform plugins | One service and service account per use case (Cloud Run), or namespace + NetworkPolicy (GKE); VPC-SC perimeters; gVisor |
| **Guardrail policy management** | `ModelArmorPlugin`, callbacks | No central policy-as-code or versioned policy distribution | Model Armor templates per tenant tier; OPA/Cedar-style policy evaluated inside a platform plugin; Sensitive Data Protection (DLP) for redaction |
| **Durable A2A task store, async work** | bounded in-memory task store (2.16) | Production persistence, retries, dead-lettering | A custom `task_store` (Firestore/Spanner/Redis); Pub/Sub + Eventarc triggers (`--trigger_sources`); Workflows or Cloud Tasks for long-running claims |
| **SLA for managed runtime** | n/a | Agent Runtime has no published SLA | Cloud Run or GKE for tier-1, multi-region with global LB; an SLO and error-budget framework |
| **Eval ops** | `adk eval`, metrics, results in GCS | No longitudinal dashboards, dataset versioning or human review queue | BigQuery over eval results; agents-cli `eval run|grade|compare`; Agent Platform Gen AI evaluation service; a labelling or HITL review tool |
| **Data residency and model governance** | the model registry | No policy tying tenants to allowed models and regions | A model-routing policy in your loader + Apigee; org policy constraints; per-region deployments |

---

## Things I couldn't fully verify (check before relying on them)
- No full LLM round-trips were run (no model credentials in the verification environment). Tool, workflow, card and plugin paths were exercised with stubs.
- How to attach a2a-sdk's `OpenTelemetryPlugin` to ADK's `RemoteA2aAgent`. Use httpx instrumentation (verified mechanism) instead.
- The GA or Preview stage of the Agent Runtime **Code Execution** sandbox and of **Agent Identity**. Google Cloud pages disagree; check the current release notes.
- Whether and when `Workflow` will be allowed as an `LlmAgent` sub-agent.
- Exact rubric field names in `test_config.json`. Validate against `src/google/adk/evaluation/eval_rubrics.py`.
- Free-tier details for Agent Runtime pricing.
