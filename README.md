# google-adk-learning-plan

A study plan and lab workspace for Google's **Agent Development Kit (ADK) for Python**. It is written for architects designing a multi-tenant agent hosting platform on Google Cloud.

- **[Overview PDF](docs/adk-learning-plan-overview.pdf)**: the plan, the architecture and the local and Google Cloud
  deployments on 14 pages with diagrams, for technology leaders and engineers getting started.
- **[The 10-day plan](adk-learning-plan/README.md)**: objectives, reading, a lab, a quiz and platform implications for each day, plus a capstone and a gap list.
- **[Labs](labs/README.md)**: a `start/` and a `solution/` for every lesson, building one running sample.
- **[Full solution](solution/README.md)**: everything put together, including the manifest-driven Cloud Run deploy.
- **[Solution docs](docs/README.md)**: architecture for five roles, a run-it-yourself walkthrough with scripted
  conversations, what to look for in traces and events, every switch, every `mise` task, deploy and teardown.
- **[TIPS.md](TIPS.md)**: ADK behaviours and gotchas found while building this. Most aren't obvious from the docs.

## Quick start

You only need [mise](https://mise.jdx.dev). It installs everything else: Python 3.14, uv, Node, gcloud and Terraform.

```bash
mise run setup               # tools, Python deps, .env, agents-cli + ADK skills for Claude Code
mise run doctor              # check tools and model credentials
mise run update:check        # later: what is out of date (mise run update applies it)
mise run test -- 1           # lesson 1, offline (no credentials needed)
mise run web -- 1 --start    # work on lesson 1 in the ADK dev UI (needs a model: edit .env)
```

To configure model access (Google Cloud console steps, `gcloud` commands, `.env` values), see **[SETUP.md](SETUP.md)**.

Then for each lesson `N`:

```bash
mise run test -- N --start   # today's tests fail until you finish the TODOs in labs/dayNN/start
mise run services -- N       # supporting services (from lesson 3): DMS MCP, labor API, parts A2A agent
mise run web -- N --start    # try it
mise run diff -- N           # compare with the reference solution
```

To see the finished system work end to end, follow **[docs/run-locally.md](docs/run-locally.md)**:

```bash
mise run services -- final --with-claim   # terminal A: shared services + the manifest-built claim service
mise run web -- final --port 8080         # terminal B: dev UI; paste the scripted conversations
```

`mise tasks` lists everything, and [docs/tasks.md](docs/tasks.md) explains what each task does and changes. Task
arguments go after `--`. `mise run lint` runs ruff, and `mise run ci` runs everything CI does (labs in sync, lint,
every tree's offline tests). Deploying creates billable resources; `mise run deploy:destroy` removes them
([docs/deploy.md](docs/deploy.md)).

### Behind a package mirror

If your uv config sends installs through a company mirror or proxy (for example `index-url` in
`~/.config/uv/uv.toml`), uv ignores the PyPI sources in `uv.lock` and resolves against the mirror instead.
`mise run setup` is built to cope with that:

- **Mirrors lag PyPI** by a week or two. `pyproject.toml` therefore allows `google-adk>=2.16.0,<2.17`, so a mirror
  that doesn't have the newest release yet still resolves. Every lesson passes on 2.16.0 and 2.16.1.
- **Mirrors can return 404 for a file they list** until they have fetched and cached it, and serve it on the next
  request. Setup retries `uv sync` and the agents-cli step up to 4 times. If it still fails, run `mise run setup`
  again.
- **uv rewrites `uv.lock` with the mirror's URLs.** Don't commit that: `uv.lock` must resolve from PyPI for
  everyone else and for CI. Discard it with `git checkout -- uv.lock`, or hide it locally with
  `git update-index --skip-worktree uv.lock` (undo with `--no-skip-worktree` before changing dependencies on purpose).

More detail in [TIPS.md](TIPS.md#tooling) and [docs/tasks.md](docs/tasks.md#setup).

## The running sample

The labs build one **automotive warranty claim** use case:
- a mock dealer management system exposed as an **MCP** server;
- a shared **parts-lookup agent** exposed over **A2A**;
- a deterministic claim **graph workflow** that pauses for an adjuster;
- **platform-owned** plugins for audit, policy, PII and telemetry;
- a **manifest-driven** deployment to Cloud Run with tracing, an eval gate and a canary.

All names, VINs, part numbers and endpoints are fictitious sample data. See [Disclaimer](#disclaimer).

## Repository layout

| Path | Contents |
|---|---|
| `adk-learning-plan/` | The plan (markdown). `mise run page` renders it to `site/index.html`. |
| `source/` | **The annotated source of truth.** `# @lab N` markers record which lesson adds which code. |
| `labs/dayNN/{start,solution}`, `labs/capstone/` | Generated from `source/` by `mise run labs:generate`. |
| `solution/` | Generated: the full final solution, clean and runnable. |
| `docs/` | How the final solution works and how to run, observe, configure, deploy and tear it down. |
| `docs/adk-learning-plan-overview.pdf` | The overview PDF. `mise run overview` rebuilds it from `scripts/build_overview.py`. |
| `scripts/*.py` | Every mise task, as portable Python run through uv. |
| `mise.toml`, `pyproject.toml`, `uv.lock` | Toolchain, tasks and dependencies (`google-adk>=2.16.0,<2.17`, locked to 2.16.1). |
| `.mcp.json` | Registers the adk-docs MCP server for Claude Code. |

## Coding with an AI agent

`mise run setup` runs `agents-cli setup --agent claude-code --workspace`. That installs [agents-cli](https://github.com/google/agents-cli) and its ADK skills into `.claude/skills/` (see [adk.dev: coding with AI](https://adk.dev/tutorials/coding-with-ai/#agents-cli)). For other agents, run `mise run setup:skills -- --agent cursor` (or `--agent all`). `.mcp.json` gives Claude Code the ADK docs over MCP, and [CLAUDE.md](CLAUDE.md) explains the repo's conventions.

## Versions and currency

Verified on **2026-12-10** against `google-adk` **2.16.1**, [adk.dev](https://adk.dev) and [google/adk-python](https://github.com/google/adk-python). ADK changes quickly: 2.0 replaced workflow agents with graph `Workflow`s, and Agent Engine was renamed Agent Runtime. Items marked Preview or Deprecated in the plan, and its "Things I couldn't fully verify" section, are the first to recheck.

## Disclaimer

**The sample is fictitious and everything here comes from public sources.** The warranty-claim scenario and all its
organisations, dealers, people, VINs, part numbers, prices, coverage plans, business rules and endpoints are invented
for teaching. Any resemblance to real systems, companies, products or business processes is coincidental.

The material was written from Google's public ADK and Google Cloud documentation, the open-source
[google/adk-python](https://github.com/google/adk-python) repository, and general, publicly available descriptions of
how vehicle warranty and dealer service processes work across the industry. The repository contains no proprietary,
confidential or non-public information from any organisation. Details: [DISCLAIMER.md](DISCLAIMER.md).

This is an independent study guide. It is not affiliated with or endorsed by Google, or by any vehicle manufacturer
or dealer.

## License

[Apache-2.0](LICENSE)
