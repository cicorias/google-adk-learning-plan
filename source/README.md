# @file 11
# Warranty claim platform sample: full solution

The finished result of all 10 lessons plus the capstone: an automotive warranty desk built with Google ADK, running
on a small multi-tenant "agent platform". It's generated from `source/` by `mise run labs:generate`, so make changes
there, not here. All names, VINs, part numbers and endpoints are fictitious.

## What runs where

```mermaid
flowchart LR
  advisor([Service advisor]) --> desk["warranty_desk<br/>LlmAgent + sub-agents"]
  adjuster([Adjuster]) --> flow["claim_flow<br/>graph Workflow, human review"]
  desk -- MCP --> dms[("DMS :8100")]
  desk -- OpenAPI --> labor[("Labor times :8300")]
  desk -- A2A --> parts["parts_lookup agent :8200"]
  flow --> dms
  kit["platform_kit: audit · claim ceiling · PII redaction ·<br/>model routing · telemetry · identity · manifest → App"] -. wraps .-> desk
```

| Process | Port | Started by | Calls a model |
|---|---|---|---|
| Claim service: the manifest-built desk (`oem_na__warranty_claim`) behind ADK's REST API | 8000 | `mise run services -- final --with-claim` | yes |
| DMS: mock dealer management system, MCP server | 8100 | `mise run services -- final` | no |
| Parts lookup: shared agent over A2A | 8200 | same | yes |
| Labor times: REST API with an OpenAPI spec | 8300 | same | no |
| OEM claims mock (needs a user bearer token) | 8400 | same | no |
| ADK dev UI: `warranty_claim`, `claim_flow` and their YAML twins | 8080 (choose) | `mise run web -- final --port 8080` | yes |

On Google Cloud, the same image runs as four private Cloud Run services (claim, dms, labor, parts), with sessions in
Agent Runtime, artifacts in GCS and traces in Cloud Trace.

## Quick start

```bash
mise run test -- final                        # offline tests, no credentials
mise run services -- final --with-claim       # terminal A: start services FIRST
mise run web -- final --port 8080             # terminal B: dev UI at http://127.0.0.1:8080
mise run traces -- --brief                    # terminal C: the latest request as a span tree
```

Then paste the scripted conversations from **[run-locally.md](../docs/run-locally.md)**. They include passing cases,
cases that must refuse, a guardrail block, a human confirmation and an adjuster review.

## Documentation

| Doc | For |
|---|---|
| [docs/architecture.md](../docs/architecture.md) | Diagrams for five perspectives: architect, engineer, prompt developer, evaluation loop, business user |
| [docs/run-locally.md](../docs/run-locally.md) | Start order, copy/paste conversations with expected results, REST examples, troubleshooting |
| [docs/evaluation.md](../docs/evaluation.md) | Eval levels (tool, agent, workflow, end to end), why each metric, reading results, fixing failures |
| [docs/observability.md](../docs/observability.md) | What to look for in events, state, traces and the audit log |
| [docs/configuration.md](../docs/configuration.md) | Every environment variable, manifest field and code constant |
| [docs/tasks.md](../docs/tasks.md) | Every `mise` task: what it does, what it writes, what it costs |
| [docs/deploy.md](../docs/deploy.md) | Deploy to Cloud Run, call it, promote, roll back and tear down |
| [TIPS.md](../TIPS.md) | ADK behaviours and gotchas found while building this |

## What's in it

| Path | Owner | What it is |
|---|---|---|
| `agents/warranty_claim/` | use case | The warranty desk (Python): agent tree, tools, callbacks, eval set |
| `agents/claim_flow/` | use case | Claim adjudication as a graph `Workflow`, with a human-review pause |
| `agents/warranty_claim_yaml/`, `agents/claim_flow_yaml/` | use case | The same two, config-driven (ADK YAML) |
| `usecases/warranty-claim/` | use case | The onboarding bundle: `manifest.yaml`, ADK YAML agents (no platform tools), evals |
| `platform_kit/` | platform | Plugins (audit, policy, PII), telemetry, auth (OAuth/Entra OBO/ID tokens), model routing, manifest compiler, catalog, policies |
| `dms_mcp/` | shared service | Mock dealer management system, an MCP server (stdio or Streamable HTTP) |
| `parts_agent/` | shared service | Shared parts-lookup agent over A2A |
| `labor_api/` | shared service | Labor-times REST API plus its OpenAPI spec |
| `oem_claims/` | shared service | Mock OEM claims API that requires a user bearer token |
| `services/entry.py`, `Dockerfile` | platform | One image with five roles (`SERVICE=claim|parts|dms|labor|oem`) |
| `deploy/terraform/` | platform | Foundation: APIs, registry, one service account per service, buckets, IAM |
| `tests/` | both | Offline tests with a scripted model; no credentials needed |

## Deploy and tear down

```bash
export GOOGLE_CLOUD_PROJECT=<project>
mise run services -- final                         # keep running: the eval gate uses the local services
mise run deploy:all                                # validate, infra, build, runtime, release (canary), gate, promote
mise run deploy:status
mise run deploy:promote -- --percent 100           # after watching the canary
mise run deploy:destroy -- --purge-buckets         # remove everything deploy:all created
```

See [docs/deploy.md](../docs/deploy.md) for what each step creates and how to call the private services.
