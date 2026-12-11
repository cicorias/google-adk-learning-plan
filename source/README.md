# @file 11
# Warranty claim platform sample: full solution

The finished result of all 10 lessons plus the capstone. It is generated from [`../source/`](../source/) by
`mise run labs:generate`, so make changes there, not here.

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

## Run it

```bash
mise run test -- final                 # 49 offline tests
mise run services -- final             # DMS (8100), parts A2A (8200), labor (8300), OEM mock (8400)
mise run web -- final                  # adk web: warranty_claim, claim_flow, and the YAML variants
mise run services -- final --with-claim   # + the manifest-built claim service on :8000
mise run traces                        # reconstruct the last request from local spans
mise run eval -- final                 # eval gate (needs a model)
```

## Deploy (capstone)

```bash
export GOOGLE_CLOUD_PROJECT=<project>
mise run deploy:all          # validate, infra, build, runtime, release (canary), gate, promote
mise run deploy:status
```

Revisions go out with `--no-traffic --tag canary`. `deploy:gate` runs `adk eval` on the manifest-built app, and
`deploy:promote` shifts the manifest's flight percentage. Promote to 100% with `mise run deploy:promote -- --percent 100`.
All names, VINs, part numbers and endpoints are fictitious.
