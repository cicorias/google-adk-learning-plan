# Deploy to Google Cloud, use it, roll back, tear down

The capstone pipeline deploys the **manifest-built** warranty use case (`usecases/warranty-claim/`) and three shared
services to private Cloud Run services, gated by evals and released as a canary. What each task does in detail:
[tasks.md § Deploy](tasks.md#deploy-capstone). The architecture: [architecture.md § 1](architecture.md#1-architect-what-runs-where).

> ☁️ 💲 This creates billable resources: Cloud Run, Cloud Build, Artifact Registry, GCS, an Agent Runtime instance and
> Gemini calls. Every service scales to zero by default (`scaling.min: 0`). Tear down with
> [`mise run deploy:destroy`](#5-tear-down) when you're done.

## 1. Before you start

- Model access already works locally (`mise run doctor`, `mise run chat -- final`).
- A project you can administer. `deploy:infra` creates service accounts and **project IAM bindings**, so you need
  Owner, or Editor plus Project IAM Admin.
- `GOOGLE_CLOUD_PROJECT` set (in `.env` or exported). Region comes from the manifest (`us-central1`).
- `mise run test -- final` passes.
- **Terminal A: `mise run services -- final`.** The eval gate runs on your machine and calls the labor and parts
  services at the URLs in your `.env`.

## 2. Ship it

```bash
mise run deploy:all        # validate → infra → build → runtime → release → gate → promote
mise run deploy:status     # URLs and state
```

Or step by step, which is easier to debug:

```mermaid
flowchart LR
  v["deploy:validate<br/>schema + banned code"] --> i["deploy:infra<br/>terraform apply"]
  i --> b["deploy:build<br/>Cloud Build → registry"]
  b --> r["deploy:release<br/>Agent Runtime + 4 services<br/>claim = canary, 0% traffic"]
  r --> g{"deploy:gate<br/>adk eval × 3"}
  g -- fail --> stop["stop: canary keeps 0%"]
  g -- pass --> p["deploy:promote<br/>canary 10%"]
  p --> full["deploy:promote -- --percent 100"]
```

What to expect the first time:

- `infra` takes a few minutes (API enablement is slow once).
- `build` uploads the tree and builds remotely; it prints the Cloud Build log URL.
- **The first `release` creates the claim service, and Cloud Run gives its first revision 100% of traffic**, so the
  very first deployment isn't protected by the gate. `promote` then reports there's no canary to shift to. From
  the second release on, each new claim revision goes out tagged `canary` with no traffic, and the gate decides.

State is kept in `.deploy/<project>.json` and Terraform state in `solution/deploy/terraform/`. Don't delete them while
resources exist: `deploy:destroy` needs them.

## 3. Use the deployed service

Everything is private (`--no-allow-unauthenticated`). As a user with `roles/run.invoker` (Owner has it), the easiest
way in is a local authenticated proxy:

```bash
gcloud run services proxy claim-oem-na-warranty-claim --region us-central1 --port 8080
# in another terminal: the same REST calls as locally (docs/run-locally.md § 4), with BASE=http://127.0.0.1:8080
curl -s localhost:8080/list-apps          # ["oem_na__warranty_claim"]
```

Talk to the canary revision only:

```bash
gcloud run services proxy claim-oem-na-warranty-claim --region us-central1 --port 8081 --tag canary
```

Or call it directly with an identity token:

```bash
URL=$(gcloud run services describe claim-oem-na-warranty-claim --region us-central1 --format 'value(status.url)')
curl -s -H "Authorization: Bearer $(gcloud auth print-identity-token)" $URL/list-apps
```

Want the dev UI on the deployed service while you test? Set `WITH_UI=1` (not for production):
`gcloud run services update claim-oem-na-warranty-claim --region us-central1 --update-env-vars WITH_UI=1`, then open
the proxy URL in a browser.

Sessions now live in the Agent Runtime instance, so they survive restarts and scale-out. Claim artifacts land in
`gs://<project>-oem-na-warranty-claim-artifacts`.

## 4. Watch, promote, roll back

- **Traces**: Cloud Trace, filter `service.name: warranty-claim`; compare `deployment.flight: canary` with `stable`.
- **Audit**: Cloud Logging, Cloud Run revision logs for the claim service:
  `jsonPayload.kind="tool_call"`.
- **Eval results**: the `…-evals` bucket.

```bash
mise run deploy:promote                    # canary to the manifest's percent (10)
mise run deploy:promote -- --percent 50
mise run deploy:promote -- --percent 100   # all traffic to the latest revision
mise run deploy:promote -- --percent 0     # roll back: canary gets nothing again
```

To pin a specific earlier revision:

```bash
gcloud run revisions list --service claim-oem-na-warranty-claim --region us-central1
gcloud run services update-traffic claim-oem-na-warranty-claim --region us-central1 --to-revisions <REVISION>=100
```

To release a change: edit `source/`, `mise run labs:generate`, `mise run ci`, then
`mise run deploy:build && mise run deploy:release && mise run deploy:gate && mise run deploy:promote`.

## 5. Tear down

| Command | Removes | Keeps |
|---|---|---|
| `mise run deploy:promote -- --percent 0` | Canary traffic | Everything |
| `mise run deploy:destroy-services` | The 4 Cloud Run services | Runtime, buckets, registry and images, service accounts, IAM |
| `mise run deploy:destroy` | Services, the Agent Runtime the pipeline created (with its sessions and memories), registry and images, service accounts, IAM bindings, empty buckets, the state file | Enabled APIs, buckets that still hold objects (it stops there) |
| `mise run deploy:destroy -- --purge-buckets` | All of the above, plus every object version in both buckets | Enabled APIs |

`deploy:destroy` asks you to type the project id; `--yes` skips that for CI. It never deletes an Agent Runtime it
didn't create (one given through `SESSION_SERVICE_URI`).

Also left behind, by design: Cloud Build's staging bucket (`<project>_cloudbuild`), logs and traces (they expire by
retention), and the gcloud config and ADC that `setup:gcloud` set up. To remove *everything*, delete the project.

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| `run 'infra' first` / `run 'build' first` | The state file has no registry or image yet: run the steps in order |
| Terraform `Error 403 … setIamPolicy` | You lack Project IAM Admin |
| `deploy:gate` fails on every case with connection errors | Local services aren't running (terminal A) |
| `deploy:gate` fails on wording only | `final_response_match_v2` below 0.6: read `--print_detailed_results`, then fix the prompt or the expected answer |
| 403 from the claim service | Your account lacks `roles/run.invoker`, or you used an access token instead of an identity token |
| Claim service returns 500 on parts calls | The parts agent's card points at the wrong host: `deploy:release` sets `PUBLIC_HOST`; rerun it |
| `terraform destroy` fails on a bucket | It still holds objects: `mise run deploy:destroy -- --purge-buckets` |
