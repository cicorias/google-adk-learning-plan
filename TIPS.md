# ADK tips and gotchas

These are small facts about how Google ADK for Python (2.16.x) actually behaves. Each one was found while reading the source, running code, or building the labs in this repo. Most aren't obvious from the docs. Each tip says how it was checked:

- **(ran)**: the code ran against `google-adk==2.16.1`.
- **(src)**: read in the installed source.
- **(docs)**: from adk.dev or the repo's CHANGELOG.

---

## Agents and composition

- **A `Workflow` can be put straight into an agent's `tools=[...]`.** The LLM can then call a whole deterministic graph as one tool. A function decorated with `@node` can be a tool too, and it can pause for human input with `RequestInput`. Use `Workflow(input_schema=SomeModel)` to give the tool typed arguments. *(src: `contributing/samples/workflows/node_as_tool`)*
- **…but a `Workflow` cannot be an `LlmAgent` sub-agent** (in `sub_agents=[...]`). The deprecation message on `SequentialAgent` says so outright. You can use tools, or make the Workflow the root. *(src)*
- **`SequentialAgent`, `ParallelAgent` and `LoopAgent` are deprecated** in favour of `Workflow`. They still run, and emit a `DeprecationWarning`. *(ran)*
- **`from google.adk import START` raises ImportError.** Use the string `"START"` in edges, or `from google.adk.workflow import START`. *(docs)*
- **Function nodes get state injected by parameter name.** `def send_email(draft: str)` receives `state["draft"]`. The special parameter `node_input` receives the previous node's output, and any parameter typed `Context` receives the context. *(src: samples `request_input`)*
- **A node's return value becomes the next node's `node_input`.** To route, return or yield `Event(route="X")`, with an edge like `(router, {"X": a, "Y": b})`. You can also yield `Event(state={...})` and `Event(message="...")` from plain generator functions. *(ran)*
- **A `Workflow` copies agent nodes when it is built** (`wf.graph.nodes` holds the copies). Changing the original `Agent` object afterwards has no effect, for example swapping its model in a test. Change the node in `wf.graph.nodes` instead. *(ran)*
- **Fan-out is a tuple of nodes, and fan-in is a `JoinNode`.** For example, `("START", (a, b, c), JoinNode(name="join"), aggregate)`. The join emits `{"a": ..., "b": ..., "c": ...}`, keyed by node name. *(src)*
- **Human-in-the-loop in a graph:** yield `RequestInput(message=...)`. The person's reply becomes the *next* node's `node_input`. To use the reply inside the *same* node, decorate it with `@node(rerun_on_resume=True)` and read `ctx.resume_inputs[interrupt_id]`. *(src)*
- **On the wire, `RequestInput` reaches clients as a function call named `adk_request_input`**, whose `id` is the interrupt id. To resume, send a `FunctionResponse(name="adk_request_input", id=<that id>, response={"text": "approve"})`. The next node receives `{"text": "approve"}` as `node_input`. *(ran)*
- **When a paused workflow resumes, earlier node outputs are re-emitted as events from history.** The LLM nodes are not called again, so filter by route or status rather than counting events. *(ran)*
- **Agent `mode`** (new in 2.x) can be `chat`, `task` or `single_turn`. `chat` sub-agents are reached with `transfer_to_agent` and take over the conversation. `task` and `single_turn` sub-agents are exposed to the parent *as tools*. Agents used as workflow nodes default to `single_turn`. *(src)*
- **`LlmAgent.global_instruction` is deprecated.** Use `GlobalInstructionPlugin` on the `App`. *(src)*
- **`Runner(plugins=...)` is deprecated.** Put plugins on `App(plugins=...)` and pass `Runner(app=app)`. *(src)*
- **`adk web` and `adk run` load `app` before `root_agent`.** If `agent.py` exports an `App` named `app`, its plugins, compaction and resumability apply in the dev UI too. *(src: `cli/utils/agent_loader.py`)*
- **The default model is `gemini-3.5-flash`** when no ancestor sets one. You can change it with `LlmAgent.set_default_model(...)`. *(src)*
- **`output_schema` now works together with `tools`.** In 1.x it disabled tools. *(src)*
- **`{key?}` in an instruction is optional templating.** A missing key renders as empty instead of raising. *(docs)*
- **Instruction templates accept prefixed state keys:** `{user:dealer_id}`, `{app:labor_rate_usd?}`, `{temp:x}`. Only one `prefix:` is allowed, and the rest must be a Python identifier. Anything else is left in the text as-is, without an error. *(src: `_is_valid_state_name`)*

## Structuring agent code: factories, settings and the globals ADK needs

- **ADK needs exactly two module-level names, and different tools look for different ones.** `adk web`, `adk run`, `adk api_server` and `get_fast_api_app` look for `app` (an `App`) first, then `root_agent`. `adk eval` (`AgentEvaluator`) looks for `root_agent`, or for an async factory `get_agent_async()` that returns `(agent, exit_stack)`. Export both: `app = build_app()` and `root_agent = app.root_agent`. *(src: `cli/utils/agent_loader.py`, `evaluation/agent_evaluator.py`)*
- **Build the tree in a factory, not at module level.** With `def build_app(settings=None) -> App` and the two exports at the bottom, every test gets its own tree from `build_app()`. Tests then swap models or tools on that fresh tree. If they changed the shared module-level `app` instead, the change would carry into the next test. It also avoids the `Workflow` copy trap above: you look up the node in the tree you just built. *(ran: `source/agents/warranty_claim/agent.py`, `tests/test_day01_agents.py`)*
- **Read configuration when a Settings object is built, not when a module is imported.** Module constants like `MODEL = os.getenv(...)` are fixed at first import. `.env` must then be loaded before that import, and tests have to call `importlib.reload`. A frozen `pydantic_settings.BaseSettings` reads the environment in `Settings()`, and tests pass `Settings(model="x")`. Use `Field(validation_alias="WARRANTY_MODEL")` plus `validate_by_name=True` to keep an existing variable name and still construct by field name. *(ran)*
- **ADK calls `require_confirmation` with the tool's arguments as keywords.** So pass configuration in with `functools.partial(needs_confirmation, threshold=...)`; a module constant isn't needed. A `**_` parameter absorbs arguments you don't use. *(src: `FunctionTool.check_require_confirmation`; ran)*
- **ADK calls `a2a_request_meta_provider(ctx, request)` positionally.** Bind extra values such as the tenant with `partial(tenant_metadata, tenant=settings.tenant)`. *(src: `_remote_a2a_agent.py`)*
- **Some module-level objects are fine:** constants, mock data, stateless node definitions such as a `JoinNode` that a YAML graph names by dotted path, and decorator registries (`mcp = MCPServer(...)`, `app = FastAPI()`). OpenTelemetry providers are process-wide by design, so a "set up once" flag is legitimate process state. Guard it with a lock, and do the check *inside* the lock. *(ran)*

## YAML (config) agents

- **YAML agents reference code by dotted name.** For example `tools: [{name: my_pkg.tools.my_tool}]`, or `before_tool_callbacks: [{name: my_pkg.callbacks.cb}]`. *(src: samples `config/core_callback_config`)*
- **A tool entry can name a *factory function* plus `args`.** The function is called as `fn(args: ToolArgsConfig) -> BaseTool`. This is the hook for platform-owned toolsets (MCP, OpenAPI) in YAML. *(src: `tools/tool_configs.py`)*
- **Built-in tools are referenced by bare name**, with optional args. For `AgentTool`, the agent must be an `AgentRefConfig`: `args: {agent: {config_path: other.yaml}, skip_summarization: true}`. The docstring's `agent: ./other.yaml` fails validation in 2.16.1. *(ran)*
- **YAML can define a graph:** use `agent_class: Workflow` with `edges:` lists. Code nodes are written like `.agent.process_input` (relative to the agent package) and other YAML agents like `generate_headline.yaml`. Routing maps work too, for example `- unrelated: generate_headline.yaml`. *(src: samples `workflows/loop_config`)*
- **`output_schema` in YAML is a code reference**, for example `output_schema: {name: pkg.module.Model}`. *(src)*
- **`model:` versus `model_code:`.** A string is resolved by the model registry. Use `model_code` when the model needs constructor arguments (LiteLlm, FallbackModel, ApigeeLlm). *(src)*
- **A YAML tool entry that names a function only calls it as a factory when `args:` is present.** Without `args`, ADK registers the function itself as a function tool. *(src: `config_agent_utils._resolve_tools`)*
- **`*_code` keys (`model_code`, `func_code`) import an attribute by dotted name; they never call it.** So `model_code` must point at a ready-built model object (or a model string). *(src: `resolve_code_reference`)*
- **…and the lookup is a plain `getattr(module, name)`, so a module-level `__getattr__` (PEP 562) works.** `platform_kit/models.py` resolves `FAST` and `REASONING` when they are looked up, so importing the module reads nothing from the environment. *(ran: `tests/test_day10_config.py`)*
- **YAML can't pass objects to a tool factory, only `args`.** A factory such as `dms_from_config(args)` therefore builds its own `Settings()` from the environment. *(ran)*
- **YAML agents can't set `mode` (2.16.1):** `LlmAgentConfig` rejects it as an extra field. Expose the agent with `name: AgentTool` (`args: {agent: {config_path: x.yaml}}`) to get single-turn, tool-style behaviour. *(ran)*
- **YAML graph chains fan out with a nested list**, for example `- [pkg.mod.check_a, pkg.mod.check_b]`. They can reuse a `JoinNode` instance defined in Python by its dotted name. *(ran)*
- **The YAML format is fine, but the `AgentConfig` *classes* are deprecated.** Config is now loaded by reflection onto class fields. The `adk create --type=config` help still says it is "not ready". *(src)*
- **YAML can't express A2A agents.** Build `RemoteA2aAgent` in code (or in a factory function). *(docs)*

## Tools

- **`ToolContext` and `CallbackContext` are aliases of one class, `google.adk.agents.Context`.** *(src)*
- **The context parameter is found by type annotation.** Any parameter typed `Context`, `ToolContext` or `CallbackContext` gets it, whatever its name. Otherwise ADK falls back to the name `tool_context`. The parameter is hidden from the tool schema. *(ran)*
- **`FunctionTool(fn, require_confirmation=callable)`** decides per call, from the arguments, whether to ask. The client sees an `adk_request_confirmation` function call and replies `{"confirmed": bool, "payload": ...}`. *(src)*
- **`OpenAPIToolset` refuses localhost, private and metadata addresses by default** (SSRF guard, since 2.13). Use `allow_private_network_access=True` for local labs. *(src)*
- **OpenAPI operationIds are converted to snake_case** to make tool names: `getPart` becomes `get_part`. *(ran)*
- **`AgentTool` keeps control in the parent, while `sub_agents` hands the conversation over.** `skip_summarization=True` returns the child's answer verbatim. *(src)*
- **`ExecuteBashTool` always asks for confirmation, but its allowlist defaults to `("*",)`.** Set a `BashToolPolicy`. *(src)*

## MCP

- **MCP is a separate extra:** `google-adk[mcp]`. Without it, `McpToolset` fails with `ModuleNotFoundError: mcp`. *(ran)*
- **The pin allows `mcp` 2.x, where `FastMCP` became `MCPServer`** (`from mcp.server.mcpserver import MCPServer`). On 2.x, older samples that import FastMCP break. *(ran)*
- **`MCPServer.run(transport="streamable-http", host=..., port=..., stateless_http=True)`** is the shape for Cloud Run. *(src)*
- **`MCPToolset` is the deprecated name. Use `McpToolset`.** *(src)*
- **ADK injects W3C trace context into the MCP request's `_meta` field, not into HTTP headers.** Your MCP server must read it from the request metadata to join the trace. *(src: `mcp_tool.py`)*
- **`McpToolset(header_provider=lambda ctx: {...})`** sets headers per request, for tenant, identity or correlation. *(src)*
- **`to_mcp_server(agent)`** exposes a whole ADK agent as an MCP server, with one ADK session per MCP connection. *(src)*
- **`RemoteMcpServer` is not a client.** It is a server-side MCP declaration for `ManagedAgent`, and ADK never connects to it itself. *(src)*

## A2A

- **A2A has been stable since 2.14.** With a2a-sdk 1.x, the agent card advertises protocol `1.0` at `/.well-known/agent-card.json`. *(ran)*
- **The `port` passed to `to_a2a(agent, port=...)` is only written into the card.** It must match the port uvicorn actually listens on. *(src)*
- **The Gen AI SDK doesn't retry by default.** With no `retry_options`, `retry_args()` stops after one attempt, so one `429 RESOURCE_EXHAUSTED` fails the turn. Setting `llm_request.config.http_options.retry_options` in a `before_model_callback` works per request (the SDK reads it on every call); `platform_kit/resilience.py` does that. *(src: `google/genai/_api_client.py` `retry_args`, line ~2043; ran)*
- **`adk eval`'s retries only cover its own process.** It adds `EnsureRetryOptionsPlugin` (7 attempts, 5 s initial delay) to the agent under test and uses the same policy for judges and the simulator. A remote agent behind A2A keeps its own policy: in our runs the parts agent made one attempt and failed while everything in the eval process recovered. *(src: `evaluation/_retry_options_utils.py`; seen in logs)*
- **The 429 body carries no detail**: just "Resource exhausted. Please try again later." ADK prepends a docs link (`_ResourceExhaustedError`). Agent, model, location and attempts have to come from your own `on_model_error_callback`. Returning an `LlmResponse` from it replaces the error with that reply. *(ran)*
- **Only `gemini-3.5-flash` and `gemini-3.5-flash-lite` answered in our test project**; `gemini-2.5-*`, `gemini-3-*` and `gemini-3.5-pro` returned 404. Check before pinning a judge model. *(ran, 2026-12-13)*
- **`RemoteA2aAgent` waits up to 600 seconds by default** (`DEFAULT_TIMEOUT`). A stalled remote agent, for example one stuck behind a Gemini 429, holds the caller's whole turn that long; pass a shorter `timeout`. *(src: `a2a/agent/_remote_a2a_agent.py`; seen in eval runs)*
- **`to_a2a` returns a plain Starlette app**, so it gets no automatic server span. Wrap it in OpenTelemetry's ASGI middleware to join incoming traces. *(src)*
- **ADK never injects `traceparent` on A2A calls itself.** On Agent Runtime it auto-instruments httpx. On Cloud Run or GKE, call `HTTPXClientInstrumentor().instrument()` yourself. *(src)*
- **To authenticate A2A calls (e.g. Cloud Run ID tokens), pass `a2a_client_factory=ClientFactory(ClientConfig(httpx_client=httpx.AsyncClient(auth=...), streaming=False))`.** ADK's own default sets `streaming=False`, while a2a-sdk's `ClientConfig` defaults to `True`. The old `httpx_client=` argument is deprecated. *(src)*
- **Behind Cloud Run, the card URL from `to_a2a` must use the public host, port 443 and https**, not the container's `PORT` (8080). This repo sets `PUBLIC_HOST`, `PUBLIC_PORT` and `PUBLIC_PROTOCOL` on the service after its first deploy. *(src)*
- **`a2a_request_meta_provider` is `(InvocationContext, A2AMessage) -> dict`.** Use it to forward tenant or correlation metadata. *(src)*
- **The default A2A task store is in-memory and bounded** (1 h, 10k tasks) and scoped per user (2.16). Use a durable store in production. *(docs: CHANGELOG)*
- **`adk api_server --a2a` only mounts agent folders that contain a hand-written `agent.json`.** *(src)*

## Sessions, state, memory, artifacts

- **`temp:` state keys are never persisted.** They are also excluded from rewind deltas. *(src)*
- **`app:` state is scoped to the ADK app name, not to a tenant.** Make app names tenant-qualified on a shared platform. *(src)*
- **Rewind never deletes.** It appends a compensating event, which is good for audit. *(src)*
- **Artifacts are versioned from 0.** A `user:` filename prefix makes an artifact visible across all of that user's sessions. *(src)*
- **2.0 added `node_info` and `output` to events.** Hand-rolled session database schemas need migrating. *(docs)*

## Callbacks and plugins

- **`FunctionTool(require_confirmation=fn)` calls `fn` with the tool's own arguments as keywords, including the context parameter.** Give it a `**_` catch-all. *(src: `function_tool.py`)*
- **A `before_tool_callback` that returns any non-None dict, even `{}`, skips the tool.** *(src)*
- **Plugins run before agent callbacks, in registration order.** A plugin that returns a value skips the remaining plugins *and* the agent's own callbacks. That is why mandatory policy belongs in plugins. *(ran)*
- **`on_agent_error_callback` and `on_run_error_callback` only notify.** The exception is always re-raised. *(src)*
- **`get_fast_api_app(agents_dir=...)` serves every package in that folder.** To serve exactly one app, such as a manifest-built use case, point it at a folder holding a single package whose `agent.py` exports `app`. *(ran: `services/entry.py`)*
- **`get_fast_api_app(extra_plugins=["pkg.mod.PluginClass"])`** takes fully qualified class names and instantiates them. It is the zero-code seam for injecting platform plugins. *(src)*
- **`ToolCallIntegrityPlugin` HMAC-stamps function calls** and rejects tampered or unstamped ones. *(src)*
- **A plugin's `before_tool_callback` runs before `require_confirmation`.** A $6,200 `submit_claim` came back blocked by `ClaimPolicyPlugin` with no `adk_request_confirmation` first: the user is never asked to approve a call that policy will refuse. *(ran: claim service, `docs/run-locally.md` A3)*
- **`ToolContext` has no `app_name` attribute.** Read it from `tool_context.session.app_name`; `getattr(ctx, "app_name", None)` silently gives `None`. *(ran: the audit log showed `"app": null`)*

## Auth

- **There is no durable or encrypted credential store built in.** Only in-memory and session-state credential services exist. *(src)*
- **Custom auth means subclassing `BaseAuthProvider`.** It needs `supported_auth_schemes` and `async get_auth_credential(auth_config, context)`. Register it with `CredentialManager.register_auth_provider(...)`. Entra on-behalf-of exchange goes here. *(src)*
- **There is no native Microsoft Entra support.** Use standard OAuth2 or OIDC schemes against `login.microsoftonline.com`, plus Workload or Workforce Identity Federation for access to GCP. *(src)*

## Observability

- **Telemetry schema v2 is the default.** Spans are `invoke_workflow`, `invoke_node`, `invoke_agent`, `execute_tool` and `generate_content`. There is **no `call_llm` span** any more. *(src)*
- **A2A calls are noisy in traces.** The a2a SDK emits its own spans (`a2a.server.events.*`, `a2a.client.*`) plus ASGI `http send` / `http receive` spans: 112 of the 168 spans in one claim turn with a single `parts_lookup` call. `mise run traces -- --brief` hides them. *(ran)*
- **MCP session set-up gets its own trace.** The DMS server's `notifications/initialized` span isn't parented to the request, so "the newest trace" is often a one-span MCP housekeeping trace; `mise run traces` now skips traces that ran no agent. *(ran)*
- **`ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS` defaults to `true`**, so prompts land in spans. Set it to `false`, and set `ADK_TELEMETRY_IGNORE_RUN_CONFIG=1` to stop per-request overrides. *(src)*
- **`adk telemetry enable|disable` is not OpenTelemetry.** It controls the ADK CLI's own usage metrics. *(src)*
- **`get_fast_api_app` extracts incoming `traceparent`.** With FastAPI ≥0.142, native tracing parents the server span correctly. *(ran)*
- **`maybe_set_otel_providers()` never overrides a global provider that is already set.** Initialise telemetry *before* building the app. *(src)*

## Evaluation

- **`adk eval` exits with code 1 on any failed case**, so it can be used directly as a CI gate. *(src)*
- **`adk test` replays recorded LLM responses through a mock model.** It is deterministic and needs no network. `--rebuild` re-records. *(src)*
- **`NOT_EVALUATED` doesn't fail a case.** When the judge model call fails (a 404 for a model the project can't reach), the metric reports `NOT_EVALUATED` and the case can still pass. Treat it as a broken run on any case that has a reference. *(ran; src: `local_eval_service.py`)*
- **`tool_trajectory_avg_score` compares arguments exactly, even with `IN_ORDER`.** An expected free-text argument (a sub-agent's `request`) never matches. Set `ignore_args: true` and check arguments with `tool_parameter_match`, whose `args_matcher` takes per-argument matchers: `exact`, `casefold`, `numeric` (with `tolerance`), `contains`, `ignore` and `semantic`. *(ran; src: `trajectory_evaluator.py`, `tool_args_matcher/`)*
- **`IN_ORDER` can't forbid a call.** Extra calls are allowed, so "never call `submit_claim`" needs a rubric (`rubric_based_tool_use_quality_v1`) or a check in code. *(src)*
- **Rubrics are judged one invocation at a time.** A rubric like "check_coverage before submit_claim" fails on turn 2 of a two-turn case because the judge can't see turn 1. Scope rubrics to "in this turn". Case-level `rubrics` are copied to every invocation and filtered by `type` (`TOOL_USE_QUALITY`, `FINAL_RESPONSE_QUALITY`). *(ran; src: `rubric_based_evaluator.py`, `local_eval_service.py`)*
- **`adk eval` can't answer `adk_request_confirmation`.** A turn that pauses for tool confirmation ends with no final response, so response metrics score 0. Lift the threshold for eval runs (`scripts/evals.py` does) and test the pause offline. *(ran)*
- **Efficiency metrics come for free.** `tool_call_count_v1`, `inference_call_count_v1`, `token_usage_v1` and `invocation_duration_v1` are reported as `INFORMATIONAL` on every case without being configured, and never fail it. *(ran)*
- **Some metrics call the Agent Platform eval service** and need project credentials: `safety_v1`, `response_evaluation_score` and the `multi_turn_*` metrics. *(src)*

## Models

- **Any `claude-*` model string runs Claude on Vertex natively, with no LiteLLM.** Credentials come from ADC plus `GOOGLE_CLOUD_PROJECT` / `GOOGLE_CLOUD_LOCATION`. *(src)*
- **`FallbackModel` only fails over on 429/5xx, and never after the first streamed chunk.** *(src)*
- **`GOOGLE_GENAI_USE_VERTEXAI` is deprecated.** Use `GOOGLE_GENAI_USE_ENTERPRISE`. *(src)*
- **The LiteLLM extra pins `litellm>=1.84,<1.106.3`.** The adk.dev LiteLLM page carries a supply-chain advisory for 1.82.7 and 1.82.8. *(docs)*

## Deployment

- **Vertex AI Agent Engine is now "Agent Runtime".** The CLI command is still `adk deploy agent_engine`, and the API resource is still `reasoningEngines`. *(docs)*
- **`adk deploy agent_engine` has no `--a2a` flag.** `adk deploy cloud_run --a2a` does. *(ran: `--help`)*
- **Python `agentplatform.Client(project=..., location=...).runtimes.create()` creates an empty Agent Runtime instance.** That is how `adk deploy agent_engine` starts. Its resource name, as `agentengine://projects/.../reasoningEngines/...`, works as the session or memory service URI for agents hosted on Cloud Run or GKE. *(src: `cli_deploy.py`)*
- **Agent Runtime has no published SLA.** Cloud Run and GKE do. *(docs)*
- **gcloud flags go after `--`** in `adk deploy cloud_run ... -- --no-allow-unauthenticated`. *(ran: `--help`)*

## Tooling

- **ADK 2.16.1, with all its extras, installs and imports on Python 3.14.** *(ran)*
- **Every lesson also passes on ADK 2.16.0**, which is why `pyproject.toml` allows `>=2.16.0,<2.17`. 2.16.1 only changes Gemini Live model handling and mTLS/token reloads on 401 in API toolsets, and the offline tests use neither. *(ran: `mise run ci` on 2.16.0, 2026-12-11)*
- **Package mirrors can lag PyPI by one to two weeks.** If your uv config points at a mirror (`index-url` in `~/.config/uv/uv.toml`), uv ignores the PyPI sources in `uv.lock`, re-resolves against the mirror and rewrites the lock. A hard `==` pin on a days-old release then fails with "no version of google-adk". The mirror can also return 404 on the first request for a file and serve it on retry: `scripts/bootstrap.py` therefore runs with `uv run --no-project` (so the implicit project sync doesn't fail before it starts) and retries `uv sync` and agents-cli setup up to 4 times. Don't commit a `uv.lock` resolved against a mirror. *(ran: zstandard 0.26.0 and grpcio 1.86.0 wheel metadata 404'd, then installed on retry, 2026-12-14)*
- **ADK can be tested offline:** subclass `BaseLlm`, yield scripted `LlmResponse`s (text or `function_call` parts), and assign the instance to `agent.model` on a tree from a fresh `build_app()`. Tools, plugins, callbacks, state, artifacts, memory and spans all run for real. See `source/tests/fakes.py`. *(ran)*
- **An MCP stdio server starts with a minimal environment:** only `HOME`, `LOGNAME`, `PATH`, `SHELL`, `TERM` and `USER`, plus whatever you put in `StdioServerParameters(env=...)`. There is no `PYTHONPATH`, so a `sys.path.insert` hack in the server script looks necessary. Start it as a module instead, with `args=["-m", "dms_mcp.server"], cwd=<tree root>`: `-m` puts the working directory on `sys.path`. *(src: `mcp/client/stdio.py`)*
- **An `MCPServer` tool can take an optional `ctx: Context | None = None` parameter** to read the request's `_meta`. The parameter is left out of the tool's input schema. *(ran)*
- **agents-cli:** `agents-cli setup --agent claude-code --workspace --skip-auth` installs the CLI (`uv tool install`) and installs the skills through `npx skills`. Without Node it copies the skills instead, and `agents-cli update` then can't update them. *(ran: `--dry-run`)*
- **With Node, `npx skills` puts the skills in `.agents/skills/` and makes each `.claude/skills/google-agents-cli-*` a symlink to them.** Git treats a symlink as a file, so a `.gitignore` pattern with a trailing slash (`google-agents-cli-*/`), which matches only directories, doesn't ignore them. The pattern has no slash. *(ran: `git status` after `agents-cli update --workspace`, 2026-12-18)*
- **Re-running `agents-cli setup` updates the skills but not the CLI.** Its `uv tool install google-agents-cli` reports "already installed" and only prints a hint to run `uv tool upgrade`, and `uvx google-agents-cli` reuses the installed version. The skills do come from GitHub (`npx skills add https://github.com/google/agents-cli`), falling back to the ones bundled with the installed CLI. So `mise run update:agents-cli` runs `uv tool upgrade google-agents-cli`, then `agents-cli update --workspace --yes` (`npx skills update`, driven by the gitignored `skills-lock.json`). *(src: `google/agents/cli/setup/cmd_setup.py`, `cmd_update.py` in agents-cli 1.18.0, 2026-12-18)*
- **Generated lesson trees are import-sorted by ruff.** Removing a lesson's blocks can leave imports out of order, or split `from x import` lines that ruff would merge. So `scripts/labs.py` runs `ruff check --select I --fix-only` on every tree it writes. It uses the repo's `--config`, and `known-first-party` is listed explicitly, so a tree rendered into a temp directory (by `labs:check`) sorts the same way. *(ran)*
- **A PII regex can eat identifiers.** The phone pattern `\+?\d[\d\s().-]{8,}\d` matched the 11-digit run inside `SAMPLE00000000002`, so the model only ever saw `SAMPLE[redacted]` and every claim failed. The offline tests passed because the scripted model never reads its prompt. The pattern now refuses to start or end inside a word, and a test keeps VINs intact. *(ran: claim service against Gemini)*
- **Nothing printed the audit log.** `AuditPlugin` logs at INFO, and Python drops INFO records unless a handler is configured. The claim service now sends `platform.audit` to stdout, which Cloud Run forwards to Cloud Logging. *(ran)*
- **A relative `TRACE_FILE` follows the working directory.** `mise run services` starts every service in the tree folder, so spans landed in `solution/.traces/` while `mise run traces` read `.traces/` at the repo root. The task now passes an absolute path. *(ran)*
- **Lint showed a real bug that the tests missed:** in days 3–7, the DMS server called `_traced()`, which only existed from day 8. Listing the tools over MCP doesn't run them, so a test now calls one. *(ran: `mise run lint`)*
