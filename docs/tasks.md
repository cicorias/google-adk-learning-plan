# mise tasks: what each one does, and what it changes

Every task is a stdlib-only Python script in `scripts/`, run with `uv run`. Pass arguments after `--`:
`mise run test -- 3 --start`. Run `mise tasks` for the one-line list, or `uv run scripts/<script>.py --help` for full
options.

Day arguments accept `1`…`10`, `03`, `day03`, `capstone` (lesson 11) and `final` (the generated `solution/`).

**Legend.** 💻 local only · ☁️ touches Google Cloud · 💲 can cost money · ⚠️ deletes or overwrites something ·
🤖 calls a model (needs credentials).

## At a glance

| Task | Effect | Needs | Writes / changes |
|---|---|---|---|
| [`setup`](#setup) | 💻 | — | `.venv/`, `.env` (if missing), `.claude/skills/` |
| [`setup:skills`](#setupskills) | 💻 | node | `.claude/skills/` (or your agent's folder) |
| [`setup:gcloud`](#setupgcloud) | ☁️ | gcloud | gcloud config, ADC file, enables Vertex AI API, `.env` |
| [`doctor`](#doctor) | 💻 | — | nothing |
| [`update:check`](#updatecheck) | 💻 | — | nothing |
| [`update`](#update) | 💻 | node | everything the `update:*` tasks below change |
| [`update:tools`](#updatetools) | 💻 | — | mise installs (not `mise.toml`) |
| [`update:deps`](#updatedeps) | 💻 | — | `uv.lock`, `.venv/` |
| [`update:agents-cli`](#updateagents-cli) | 💻 | node | the `agents-cli` uv tool, `.claude/skills/` |
| [`update:mcp`](#updatemcp) | 💻 | — | uv cache |
| [`labs:generate`](#labsgenerate) | ⚠️ | — | **replaces** `labs/*/` and `solution/` |
| [`labs:check`](#labscheck) | 💻 | — | nothing |
| [`labs:list`](#labslist) | 💻 | — | nothing |
| [`test`](#test) | 💻 | — | nothing |
| [`lint`](#lint) | 💻 | — | with `--fix`: `scripts/` |
| [`ci`](#ci) | 💻 | — | nothing |
| [`services`](#services) | 💻 🤖 | model (parts agent, claim) | `.traces/spans.jsonl`; ports 8000–8400 |
| [`web`](#web) | 💻 🤖 | model | with `--session sqlite`: `.adk/sessions.db` |
| [`chat`](#chat) | 💻 🤖 | model | same |
| [`api`](#api) | 💻 🤖 | model | same |
| [`diff`](#diff) | 💻 | — | nothing |
| [`eval`](#eval) | 🤖 💲 | model, running services | optional: results to `gs://` |
| [`traces`](#traces) | 💻 | — | with `--clear`: ⚠️ deletes `.traces/spans.jsonl` |
| [`deploy:validate`](#deployvalidate) | 💻 | — | nothing |
| [`deploy:infra`](#deployinfra) | ☁️ 💲 | gcloud, terraform | GCP resources, `.deploy/<project>.json`, terraform state |
| [`deploy:build`](#deploybuild) | ☁️ 💲 | infra | an image in Artifact Registry |
| [`deploy:release`](#deployrelease) | ☁️ 💲 | build | Agent Runtime instance, 4 Cloud Run services, IAM |
| [`deploy:gate`](#deploygate) | 🤖 💲 | running local services | eval results in the evals bucket |
| [`deploy:promote`](#deploypromote) | ☁️ | release | Cloud Run traffic split |
| [`deploy:all`](#deployall) | ☁️ 💲 | all of the above | all of the above |
| [`deploy:status`](#deploystatus) | ☁️ (read) | — | nothing |
| [`deploy:destroy-services`](#deploydestroy-services) | ☁️ ⚠️ | — | deletes the Cloud Run services |
| [`deploy:destroy`](#deploydestroy) | ☁️ ⚠️ | — | deletes everything `deploy:all` created |
| [`page`](#page) | 💻 | — | `site/index.html` |
| [`overview`](#overview) | 💻 | Chrome, Chromium or Edge | `docs/adk-learning-plan-overview.pdf`, `docs/overview/overview.html` |

---

## Setup

### `setup`
`mise install` (Python 3.14, uv, Node 24, gcloud, Terraform from `mise.toml`), then `scripts/bootstrap.py`.
The script is stdlib-only and runs with `uv run --no-project`, so its own `uv sync` is the first command to touch
the package index:

1. `uv sync`: creates `.venv/` from `uv.lock`. Tried up to 4 times, because package mirrors can return 404 for a
   file they list until they have cached it.
2. Copies `.env.example` to `.env` **only if `.env` doesn't exist**.
3. `uvx google-agents-cli setup --skip-auth --workspace --agent claude-code`: installs the ADK skills into
   `.claude/skills/`. Also tried up to 4 times; a failure is reported but doesn't stop setup.
4. `labs:check` (reports drift; doesn't fail setup).

Options (`uv run --no-project scripts/bootstrap.py --help`): `--agent cursor` (repeatable, or `all`),
`--global-skills` (user scope instead of this repo), `--skip-agents-cli`, `--skills-only`.
`AGENTS_CLI_AGENT` sets the default agent.

### `setup:skills`
Only step 3 above. Use it to add skills for another coding agent: `mise run setup:skills -- --agent cursor`.

### `setup:gcloud`
Sets up Vertex access with Application Default Credentials, in six steps that each skip if already done:

1. `gcloud auth login` (skipped if an account is active).
2. Picks the project: `--project`, else `GOOGLE_CLOUD_PROJECT` (env, then `.env`), else gcloud's configured project;
   asks you to confirm in a terminal. Runs `gcloud config set project` (**changes your global gcloud config**).
3. Checks billing; stops if billing is disabled.
4. `gcloud services enable aiplatform.googleapis.com` (☁️ enables an API in the project).
5. `gcloud auth application-default login` (writes the ADC file in your gcloud config folder).
6. `gcloud auth application-default set-quota-project <project>`.

Then writes `GOOGLE_CLOUD_PROJECT=<project>` and `GOOGLE_GENAI_USE_ENTERPRISE=true` into `.env`, keeping every other
line. Options: `--force-login` (redo both logins), `--no-env` (leave `.env` alone). It warns if `GOOGLE_API_KEY` is
also set, because the key wins.

### `doctor`
Prints tool versions, which model access is configured (API key, or Vertex plus a working ADC token), and whether
`solution/`, `labs/`, `.env`, `.mcp.json` and `.claude/skills` exist. Exits non-zero only if `uv` or Python is
missing. It makes no model call; `mise run chat -- 1` is the real check.

---

## Updating

`scripts/update.py` updates what `setup` installed, **within the version ranges already pinned**. Moving a range
(a new Python minor or Node major in `mise.toml`, a new google-adk minor in `pyproject.toml`) is a deliberate edit,
plus CLAUDE.md for ADK. After any update, run `mise run ci` and review `git diff uv.lock`.

### `update:check`
Changes nothing. Shows `mise outdated` (in range) and `mise outdated --bump` (outside the ranges),
`uv lock --upgrade --dry-run`, the latest google-adk on PyPI against the lock, and `uv tool list --outdated`.

### `update`
`update:tools`, `update:deps`, `update:agents-cli` and `update:mcp`, in that order.

### `update:tools`
`mise upgrade`: the newest release inside each range in `mise.toml` (for example the latest 3.14.x). `mise.toml` is not
changed. `mise run update:tools -- node` upgrades only Node.

### `update:deps`
`uv lock --upgrade`, then `uv sync`, each tried up to 4 times. They use the index your uv config sets
(`~/.config/uv/uv.toml`, `UV_INDEX_URL` or `UV_DEFAULT_INDEX`), so a company proxy or mirror works. The committed
`uv.lock` must resolve from pypi.org, though: if the new lock names another index, the task says so, and you
shouldn't commit it. Where pypi.org is reachable, `-- --pypi` resolves from it for this run only. Use
`-- --package ruff` (repeatable) to upgrade only some packages.

### `update:agents-cli`
`uv tool upgrade google-agents-cli`, then `agents-cli update --workspace --yes`, which updates the skills in
`.claude/skills/` through `npx skills`. `setup:skills` alone doesn't upgrade the CLI (see TIPS.md). Use
`-- --global` if you installed the skills with `--global-skills`. Restart your coding agent afterwards.

### `update:mcp`
For each `uvx` server in `.mcp.json` (the ADK docs server, `mcpdoc`), runs `uvx --refresh … --version` so the
cached environment is rebuilt with the latest release. Restart your coding agent afterwards.

## Labs and code quality

### `labs:generate`
⚠️ **Deletes and rebuilds** every `labs/<lesson>/` folder and the whole `solution/` folder from `source/`, then sorts
imports with ruff. Anything you typed in `labs/*/start` or `solution/` is lost: work in a copy, or commit first.
Local runtime files under those folders (for example `solution/.traces/`) go too.

### `labs:check`
Generates into a temporary folder and compares it with `labs/` and `solution/`. Fails (exit 1) with up to 40
differences if they're out of sync. CI runs this.

### `labs:list`
One line per lesson: folder, number of TODOs, title.

### `test`
Runs pytest on a tree with the scripted fake model (`tests/fakes.py`). **No credentials, no network.**

| Command | Tree |
|---|---|
| `mise run test` / `-- final` | `solution/` |
| `-- 3` | `labs/day03/solution` |
| `-- 3 --start` | `labs/day03/start`: today's tests fail until you finish the TODOs |
| `-- all` | `solution/`, every lesson's solution, and every start against the **earlier** lessons' tests |
| `-- 3 -- -k mcp` | extra pytest arguments after a second `--` |

### `lint`
ruff with the rules in `pyproject.toml`: full rules on `scripts/`, `solution/` and every lesson's solution; import
order only on start trees (their stubs leave unused imports on purpose). `source/` is skipped, because its markers
make it invalid as any single lesson. `--fix` applies safe fixes to `scripts/` only.

### `ci`
`labs:check` → `lint` → `test -- all`. Run it before every commit; it's what GitHub Actions runs.

---

## Running agents locally

### `services`
Starts the supporting services for a lesson as child processes, until `Ctrl-C`:

| Service | Port | From lesson | Process |
|---|---|---|---|
| labor (REST + OpenAPI) | 8300 | 3 | `uvicorn labor_api.app:app` |
| dms (MCP, Streamable HTTP at `/mcp`) | 8100 | 3 | `python -m dms_mcp.server streamable-http` |
| parts (A2A agent; **calls a model**) | 8200 | 4 | `uvicorn parts_agent.agent:a2a_app` |
| oem (mock claims API, needs a bearer token) | 8400 | 7 | `uvicorn oem_claims.app:app` |
| claim (manifest-built use case) | 8000 | `--with-claim` | `python -m services.entry claim` |

All bind to `127.0.0.1`. Every service gets an absolute `TRACE_FILE`, so spans from all of them land in the same
`.traces/spans.jsonl` that `mise run traces` reads. If one service exits, the rest are stopped.

Options: `--start` (serve the start tree), `--with-claim`, `--dms-stdio` (don't start DMS over HTTP; the desk spawns
it itself).

### `web`
`adk web` (the dev UI) on `<tree>/agents`, which lists every app folder in it. For `final`: `warranty_claim`,
`claim_flow`, `warranty_claim_yaml`, `claim_flow_yaml`. Options: `--start`, `--port N` (default 8000),
`--session sqlite` (keep sessions in `.adk/sessions.db` across restarts), and extra `adk` flags after a second `--`.

### `chat`
`adk run` (terminal chat) for one app: `mise run chat -- final` (warranty_claim) or `mise run chat -- final claim_flow`.

### `api`
`adk api_server`: the same REST API as the claim service (`/list-apps`, `/run`, `/run_sse`, sessions, artifacts),
over every app in the tree, with no UI. Useful for scripting against `claim_flow` or the YAML variants.

### `diff`
Prints a unified diff from a lesson's `start/` to its `solution/`, and the number of changed files. Read-only.

### `eval`
`adk eval` with the tree's eval set and `test_config.json`. **Exits non-zero if any case fails**, which is what
makes it a gate. 🤖 It calls the model for every case, plus the LLM judges (`gemini-3.5-flash`, 3 samples) and
the user simulator (`gemini-3.5-flash-lite`), so it costs real tokens. It lifts `CONFIRM_ABOVE_USD` for the run (`EVAL_CONFIRM_ABOVE_USD`),
because `adk eval` can't answer a confirmation pause. Metrics, cases and how to read results: [evaluation.md](evaluation.md).

| Option | Effect |
|---|---|
| `-- final` / `-- 9` / `-- capstone` | Which tree (lesson 9 onward) |
| `--num-runs N` | Repeat every case N times (default 1; the deploy gate uses the manifest's `num_runs: 3`) |
| `--manifest` | Evaluate the **manifest-built** app and the use-case bundle's eval set, as deploy does |
| `--storage gs://…` | Keep results in a bucket (`ADK_EVAL_STORAGE_URI`) |
| `--parallelism N` | Cases run at once (default 2, `EVAL_PARALLELISM`). Lower it if you see 429s |

`EVAL_JUDGE_MODEL` and `EVAL_SIMULATOR_MODEL` swap the judge or simulator model for one run without editing
`test_config.json`, for example to put the judge on another model's quota ([evaluation.md § 9](evaluation.md#9-429-resource_exhausted-where-it-comes-from-and-what-to-do)).

Start `mise run services -- final` first: the eval runs the real tools.

### `traces`
Reads `.traces/spans.jsonl` (or `TRACE_FILE`) and prints a trace as an indented tree, with timing offset,
duration, service and key attributes (model, tokens, tool, HTTP status).

| Option | Prints |
|---|---|
| (none) | The newest trace that ran an agent (skips MCP session set-up and other housekeeping) |
| `--brief` | Same, without a2a SDK internals and ASGI send/receive spans |
| `--list` | One line per trace: id, start time, span count, root span |
| `--trace <prefix>` | One trace |
| `--all` | Every trace |
| `--clear` | ⚠️ Deletes the span file |

The span file grows forever; clear it between experiments. See [observability.md](observability.md#traces-where-the-time-went).

---

## Deploy (capstone)

All deploy tasks read `GOOGLE_CLOUD_PROJECT` (env or `.env`, or `--project`), take the region from the manifest
(`runtime.region`, or `--region`), and deploy the `solution/` tree (`--tree capstone` or `TREE=capstone` for
`labs/capstone/solution`). They keep their state (registry, image, service accounts, bucket names, runtime id,
URLs) in **`.deploy/<project>.json`**, which is gitignored. Steps read what earlier steps wrote there, so run them in
order. Terraform state stays local, in `solution/deploy/terraform/`. Full walkthrough: [deploy.md](deploy.md).

### `deploy:validate`
Validates `usecases/warranty-claim/manifest.yaml` against the schema (`platform_kit/manifest.py`), checks that every
file and `catalog://` ref it names exists, and scans `agents/` and the bundle for banned code
(`UnsafeLocalCodeExecutor`, `except BaseException`, `Runner(plugins=)`). Local and read-only.

### `deploy:infra`
☁️ 💲 `terraform init` + `apply -auto-approve` in `deploy/terraform/`. Creates or updates:

- 11 enabled APIs: Cloud Run, Artifact Registry, Cloud Build, Vertex AI, Telemetry, Cloud Trace, Logging,
  Monitoring, IAM, IAM Credentials, Secret Manager (left enabled on destroy);
- Artifact Registry repo `agents` (Docker) in the region;
- service accounts `claim-`, `parts-`, `dms-`, `labor-oem-na-warranty-claim`, each with trace, log and metric writer
  roles (`claim` and `parts` also get `roles/aiplatform.user`);
- buckets `<project>-oem-na-warranty-claim-artifacts` (versioned, claim SA is object admin) and `…-evals`.

Writes the Terraform outputs into `.deploy/<project>.json`.

### `deploy:build`
☁️ 💲 Copies the tree plus `pyproject.toml` and `uv.lock` into a temporary build context (without tests, caches,
traces and Terraform state), and runs `gcloud builds submit --tag <registry>/platform:<YYYYmmdd-HHMMSS>`. No local
Docker needed. Records the image in the state file.

### `deploy:release`
☁️ 💲 Two steps:

1. **runtime**: if the manifest asks for `state.sessions: durable`, creates an empty **Agent Runtime** instance and
   records `agentengine://…` as the session URI. Skipped if `SESSION_SERVICE_URI` is set or one is already recorded.
2. **release**: deploys `dms`, `labor` and `parts` (stable, 0 min instances), points the parts agent's A2A card at its
   own HTTPS URL, then deploys `claim` with the shared services' URLs, the artifact bucket and the session URI.
   The **first** claim deploy takes 100% of traffic; **later** ones go out as a revision tagged `canary` with
   `--no-traffic`. Finally, grants the claim SA `roles/run.invoker` on the three shared services.

All services are `--no-allow-unauthenticated`, 1 CPU, 1 GiB, scaling from the manifest (`min` applies to claim
only), with `TRACE_TO_CLOUD=1` and message content kept out of spans.

### `deploy:gate`
🤖 💲 Runs `mise run eval -- final --manifest --num-runs 3` on **your machine** against the manifest-built app
(the same code as the image), storing results in the evals bucket. A failed case exits non-zero and stops
`deploy:all` before promotion. It doesn't call the deployed service, and its tools use `LABOR_API_URL` /
`PARTS_AGENT_URL` from your `.env`, so **keep `mise run services -- final` running**.

### `deploy:promote`
☁️ Moves traffic: `--to-tags canary=<percent>`, with the manifest's `runtime.flight.percent` (10) by default.
`mise run deploy:promote -- --percent 100` sends all traffic to the latest revision (`--to-latest`).

### `deploy:all`
`validate → infra → build → runtime → release → gate → promote`, stopping at the first failure.

### `deploy:status`
Prints the state file and each service's current URL (or `(not deployed)`). Read-only.

### `deploy:destroy-services`
☁️ ⚠️ Deletes the four Cloud Run services (claim first). Keeps the runtime, buckets, registry and service accounts, so
the next `deploy:release` is quick.

### `deploy:destroy`
☁️ ⚠️ Undoes `deploy:all`, in reverse order. It asks you to type the project id (or pass `--yes`):

1. deletes the four Cloud Run services;
2. deletes the Agent Runtime instance **if this pipeline created it** (with `force`, so its sessions and memories
   go too). A runtime from `SESSION_SERVICE_URI` is left alone;
3. with `--purge-buckets`, deletes every object version in both buckets. Without it, `terraform destroy` stops at a
   bucket that still holds claim artifacts or eval results;
4. `terraform destroy`: registry **and its images**, service accounts, IAM bindings and buckets. Enabled APIs stay
   enabled;
5. deletes `.deploy/<project>.json`.

```bash
mise run deploy:destroy -- --purge-buckets         # interactive
mise run deploy:destroy -- --purge-buckets --yes   # CI
```

Not removed: enabled APIs, Cloud Build's own staging bucket (`<project>_cloudbuild`), Cloud Logging and Trace data
(they expire under their retention policies), and changes `setup:gcloud` made.

---

## Docs

### `page`
Renders `adk-learning-plan/README.md` into the self-contained `site/index.html` (for GitHub Pages).

### `overview`
Builds the overview PDF, `docs/adk-learning-plan-overview.pdf`: the plan, the architecture, and the local and Google
Cloud deployments, for technology leaders and engineers getting started. `scripts/build_overview.py` holds the text
and draws the whiteboard-style diagrams in code (`scripts/sketch.py`, with the Kalam font in `docs/overview/fonts/`),
writes `docs/overview/overview.html`, then prints it with a headless Chrome, Chromium or Edge. Set `CHROME=/path` if
none is on `PATH`; `-- --html` writes only the HTML. The text summarises the plan and `docs/`: update it when they
change. It prints a warning if a diagram label no longer fits its box.
