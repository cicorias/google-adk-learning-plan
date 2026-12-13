"""Capstone pipeline: manifest-driven deploy of the warranty use case to Cloud Run (gcloud + terraform, no Docker).

    uv run scripts/deploy.py validate          # manifest schema + platform static checks
    uv run scripts/deploy.py infra             # terraform: APIs, registry, service accounts, buckets, IAM
    uv run scripts/deploy.py build             # Cloud Build -> Artifact Registry (one image, all services)
    uv run scripts/deploy.py runtime           # Agent Runtime instance for durable sessions + Memory Bank
    uv run scripts/deploy.py release           # deploy revisions: shared services, then claim as tagged canary
    uv run scripts/deploy.py gate              # eval gate (adk eval on the manifest-built app); non-zero = stop
    uv run scripts/deploy.py promote [--percent N]   # shift traffic to the canary (default: manifest percent)
    uv run scripts/deploy.py all               # validate -> infra -> build -> runtime -> release -> gate -> promote
    uv run scripts/deploy.py status            # state file + live URLs
    uv run scripts/deploy.py destroy-services  # delete the four Cloud Run services only
    uv run scripts/deploy.py destroy [--purge-buckets] [--yes]
                                               # services, the Agent Runtime this pipeline created, then
                                               # terraform destroy (registry + images, service accounts, IAM,
                                               # buckets), then the state file

Settings: GOOGLE_CLOUD_PROJECT (required), GOOGLE_CLOUD_LOCATION/region from the manifest, TREE=final|capstone.
State (URLs, image, runtime id) is kept in .deploy/<project>.json (gitignored).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from _common import ROOT, load_dotenv, need, parse_day, py, run, tree_env, tree_for

SHARED = ["dms", "labor", "parts"]  # deployed before the claim service; claim calls them


def settings(args: argparse.Namespace) -> dict:
    env = {**load_dotenv(), **os.environ}
    project = args.project or env.get("GOOGLE_CLOUD_PROJECT")
    if not project:
        raise SystemExit("set GOOGLE_CLOUD_PROJECT (in .env) or pass --project")
    tree = tree_for(parse_day(args.tree), "solution")
    manifest_path = tree / "usecases" / "warranty-claim" / "manifest.yaml"
    import yaml

    m = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    region = args.region or m["runtime"]["region"]
    prefix = f"{m['metadata']['tenant']}-{m['metadata']['name']}"
    state_file = ROOT / ".deploy" / f"{project}.json"
    state = json.loads(state_file.read_text()) if state_file.exists() else {}
    return {"project": project, "region": region, "tree": tree, "manifest": m, "manifest_path": manifest_path,
            "prefix": prefix, "state_file": state_file, "state": state, "env": env}


def save(s: dict) -> None:
    s["state_file"].parent.mkdir(exist_ok=True)
    s["state_file"].write_text(json.dumps(s["state"], indent=2))


def gcloud(*a: str, capture: bool = False) -> str:
    cmd = [need("gcloud", "Run: mise install"), *a]
    if capture:
        out = subprocess.run(cmd, capture_output=True, text=True)
        return out.stdout.strip() if out.returncode == 0 else ""
    run(cmd)
    return ""


def tf(s: dict, *a: str) -> str:
    tdir = s["tree"] / "deploy" / "terraform"
    cmd = [need("terraform", "Run: mise install"), f"-chdir={tdir}", *a]
    if a and a[0] == "output":
        return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
    run(cmd)
    return ""


def service_name(s: dict, svc: str) -> str:
    return f"{svc}-{s['prefix']}"[:49]


# ----------------------------------------------------------------------------------------------- steps
def step_validate(s: dict) -> None:
    run([*py(), "-m", "platform_kit.policies", str(s["manifest_path"])], cwd=s["tree"], env=tree_env(s["tree"]))


def step_infra(s: dict) -> None:
    tf(s, "init", "-input=false", "-upgrade")
    tf(s, "apply", "-input=false", "-auto-approve", f"-var=project_id={s['project']}", f"-var=region={s['region']}",
       f"-var=tenant={s['manifest']['metadata']['tenant']}", f"-var=use_case={s['manifest']['metadata']['name']}")
    out = json.loads(tf(s, "output", "-json"))
    s["state"].update({k: v["value"] for k, v in out.items()})
    save(s)


def step_build(s: dict) -> None:
    registry = s["state"].get("registry") or raise_("run `infra` first")
    tag = time.strftime("%Y%m%d-%H%M%S")
    image = f"{registry}/platform:{tag}"
    with tempfile.TemporaryDirectory() as ctx:  # build context = tree + the uv project files
        ctx_path = Path(ctx) / "ctx"
        shutil.copytree(s["tree"], ctx_path, ignore=shutil.ignore_patterns(
            "__pycache__", ".traces", ".adk", ".terraform", "*.tfstate*", "tests"))
        for f in ("pyproject.toml", "uv.lock"):
            shutil.copy(ROOT / f, ctx_path / f)
        gcloud("builds", "submit", str(ctx_path), f"--tag={image}", f"--project={s['project']}",
               f"--region={s['region']}")
    s["state"]["image"] = image
    save(s)


def step_runtime(s: dict) -> None:
    if s["manifest"]["state"]["sessions"] != "durable":
        print("manifest asks for ephemeral sessions; skipping")
        return
    if uri := s["env"].get("SESSION_SERVICE_URI") or s["state"].get("session_uri"):
        print(f"using {uri}")
        s["state"]["session_uri"] = uri
        save(s)
        return
    import agentplatform  # installed with google-adk[gcp]

    client = agentplatform.Client(project=s["project"], location=s["region"])
    runtime = client.runtimes.create()  # empty Agent Runtime: hosts Sessions + Memory Bank for Cloud Run
    s["state"]["session_uri"] = f"agentengine://{runtime.api_resource.name}"
    s["state"]["runtime_created"] = True  # only `destroy` deletes runtimes this pipeline created
    save(s)
    print(f"created {s['state']['session_uri']}")


def _url(s: dict, svc: str) -> str:
    return gcloud("run", "services", "describe", service_name(s, svc), f"--region={s['region']}",
                  f"--project={s['project']}", "--format=value(status.url)", capture=True)


def _deploy(s: dict, svc: str, env: dict[str, str], *, canary: bool) -> None:
    sa = s["state"]["service_accounts"][svc]
    scaling = s["manifest"]["runtime"]["scaling"]
    exists = bool(_url(s, svc))
    args = ["run", "deploy", service_name(s, svc), f"--image={s['state']['image']}", f"--region={s['region']}",
            f"--project={s['project']}", f"--service-account={sa}", "--no-allow-unauthenticated",
            f"--min-instances={scaling['min'] if svc == 'claim' else 0}", f"--max-instances={scaling['max']}",
            f"--concurrency={scaling['concurrency']}", "--cpu=1", "--memory=1Gi", "--port=8080",
            "--set-env-vars=" + ",".join(f"{k}={v}" for k, v in {"SERVICE": svc, **env}.items())]
    if canary and exists:
        args += [f"--tag={s['manifest']['runtime']['flight']['tag']}", "--no-traffic"]
    gcloud(*args)


def _invoker(s: dict, target: str, caller: str) -> None:
    gcloud("run", "services", "add-iam-policy-binding", service_name(s, target), f"--region={s['region']}",
           f"--project={s['project']}", f"--member=serviceAccount:{s['state']['service_accounts'][caller]}",
           "--role=roles/run.invoker", "--quiet")


def step_release(s: dict) -> None:
    if "image" not in s["state"]:
        raise SystemExit("run `build` first")
    common = {"TRACE_TO_CLOUD": "1", "GOOGLE_CLOUD_PROJECT": s["project"], "GOOGLE_CLOUD_LOCATION": s["region"],
              "GOOGLE_GENAI_USE_ENTERPRISE": "true", "TENANT_ID": s["manifest"]["metadata"]["tenant"],
              "USECASE_ID": s["manifest"]["metadata"]["name"], "ADK_CAPTURE_MESSAGE_CONTENT_IN_SPANS": "false"}
    for svc in SHARED:
        _deploy(s, svc, {**common, "OTEL_SERVICE_NAME": svc, "FLIGHT": "stable"}, canary=False)
    parts_url = _url(s, "parts")
    gcloud("run", "services", "update", service_name(s, "parts"), f"--region={s['region']}",
           f"--project={s['project']}", "--update-env-vars=PUBLIC_HOST=" + parts_url.removeprefix("https://")
           + ",PUBLIC_PORT=443,PUBLIC_PROTOCOL=https")
    urls = {svc: _url(s, svc) for svc in SHARED}
    claim_env = {**common, "OTEL_SERVICE_NAME": "warranty-claim", "FLIGHT": "canary",
                 "DMS_MCP_URL": f"{urls['dms']}/mcp", "LABOR_API_URL": urls["labor"], "PARTS_AGENT_URL": urls["parts"],
                 "ARTIFACT_SERVICE_URI": f"gs://{s['state']['artifact_bucket']}"}
    if s["state"].get("session_uri"):
        claim_env["SESSION_SERVICE_URI"] = s["state"]["session_uri"]
        if s["manifest"]["state"]["memory"] == "memory-bank":
            claim_env["MEMORY_SERVICE_URI"] = s["state"]["session_uri"]
    _deploy(s, "claim", claim_env, canary=True)
    for svc in SHARED:
        _invoker(s, svc, "claim")
    s["state"]["urls"] = {**urls, "claim": _url(s, "claim")}
    save(s)
    print(json.dumps(s["state"]["urls"], indent=2))


def step_gate(s: dict) -> None:
    """Run the manifest's eval set against the exact tree being shipped. Fails the pipeline on any failed case."""
    m = s["manifest"]["eval"]
    cmd = [*py(), str(ROOT / "scripts" / "evals.py"), "capstone" if s["tree"].parent.name == "capstone" else "final",
           "--manifest", "--num-runs", str(m["num_runs"])]
    if bucket := s["state"].get("eval_bucket"):
        cmd += ["--storage", f"gs://{bucket}"]
    run(cmd, cwd=ROOT, env={**os.environ, "GOOGLE_CLOUD_PROJECT": s["project"],
                            "GOOGLE_CLOUD_LOCATION": s["region"], "GOOGLE_GENAI_USE_ENTERPRISE": "true"})


def step_promote(s: dict, percent: int | None) -> None:
    flight = s["manifest"]["runtime"]["flight"]
    pct = flight["percent"] if percent is None else percent
    name = service_name(s, "claim")
    described = gcloud("run", "services", "describe", name, f"--region={s['region']}", f"--project={s['project']}",
                       "--format=json", capture=True)
    tags = {t.get("tag") for t in json.loads(described or "{}").get("status", {}).get("traffic", [])}
    if flight["tag"] not in tags:
        # The first release creates the service, and Cloud Run sends 100% to a new service's first revision, so
        # there is no tagged canary to shift traffic to yet. Later releases add one (--tag canary --no-traffic).
        print(f"{name}: no '{flight['tag']}' revision (first release already serves 100%); nothing to promote")
        return
    if pct >= 100:
        gcloud("run", "services", "update-traffic", name, "--to-latest", f"--region={s['region']}",
               f"--project={s['project']}")
    else:
        gcloud("run", "services", "update-traffic", name, f"--to-tags={flight['tag']}={pct}",
               f"--region={s['region']}", f"--project={s['project']}")


def step_status(s: dict) -> None:
    print(json.dumps({k: v for k, v in s["state"].items()}, indent=2))
    for svc in [*SHARED, "claim"]:
        print(svc, _url(s, svc) or "(not deployed)")


def step_destroy_services(s: dict) -> None:
    for svc in ["claim", *SHARED]:
        if not _url(s, svc):
            print(f"{service_name(s, svc)}: not deployed")
            continue
        gcloud("run", "services", "delete", service_name(s, svc), f"--region={s['region']}",
               f"--project={s['project']}", "--quiet")
    s["state"].pop("urls", None)
    save(s)


def _confirm(s: dict, yes: bool) -> None:
    if yes:
        return
    if not sys.stdin.isatty():
        raise SystemExit("destroy deletes cloud resources: pass --yes to run it non-interactively")
    print(f"This deletes the {s['prefix']} services, Agent Runtime, registry, buckets and service accounts "
          f"in project {s['project']}.")
    if input("Type the project ID to continue: ").strip() != s["project"]:
        raise SystemExit("aborted")


def step_destroy(s: dict, *, purge_buckets: bool, yes: bool) -> None:
    """Undo deploy:all in reverse order. APIs stay enabled (terraform sets disable_on_destroy = false)."""
    _confirm(s, yes)
    print("\n=== Cloud Run services", flush=True)
    step_destroy_services(s)

    print("\n=== Agent Runtime", flush=True)
    uri = s["state"].get("session_uri", "")
    if uri and s["state"].get("runtime_created"):
        import agentplatform

        client = agentplatform.Client(project=s["project"], location=s["region"])
        client.runtimes.delete(name=uri.removeprefix("agentengine://"), force=True)  # force: sessions + memories
        print(f"deleted {uri}")
    elif uri:
        print(f"kept {uri}: this pipeline didn't create it (SESSION_SERVICE_URI, or a state file from before "
              "`destroy` existed). Delete it in the console under Agent Platform > Agent Runtime if it is yours.")
    else:
        print("none recorded")

    print("\n=== buckets", flush=True)
    buckets = [b for b in (s["state"].get("artifact_bucket"), s["state"].get("eval_bucket")) if b]
    if purge_buckets:
        for b in buckets:  # the artifact bucket is versioned, so remove every object version
            run([need("gcloud", "Run: mise install"), "storage", "rm", "--recursive", "--all-versions",
                 f"gs://{b}/**", f"--project={s['project']}"], check=False)
    elif buckets:
        print("not emptied: terraform destroy fails on a bucket that still holds objects (claim artifacts, eval "
              "results). Re-run with --purge-buckets to delete them.")

    print("\n=== terraform destroy", flush=True)
    tf(s, "init", "-input=false")
    tf(s, "destroy", "-input=false", "-auto-approve", f"-var=project_id={s['project']}",
       f"-var=region={s['region']}", f"-var=tenant={s['manifest']['metadata']['tenant']}",
       f"-var=use_case={s['manifest']['metadata']['name']}")
    s["state_file"].unlink(missing_ok=True)
    print(f"removed {s['state_file'].relative_to(ROOT)}")


def raise_(msg: str):
    raise SystemExit(msg)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=["validate", "infra", "build", "runtime", "release", "gate", "promote", "all",
                                     "status", "destroy-services", "destroy"])
    ap.add_argument("--project")
    ap.add_argument("--region")
    ap.add_argument("--tree", default=os.getenv("TREE", "final"), help="final (solution/) or capstone")
    ap.add_argument("--percent", type=int)
    ap.add_argument("--purge-buckets", action="store_true", help="destroy: empty the buckets first")
    ap.add_argument("--yes", action="store_true", help="destroy: don't ask for confirmation")
    args = ap.parse_args()
    s = settings(args)
    steps = {"validate": step_validate, "infra": step_infra, "build": step_build, "runtime": step_runtime,
             "release": step_release, "gate": step_gate, "status": step_status,
             "destroy-services": step_destroy_services}
    if args.step == "all":
        for name in ["validate", "infra", "build", "runtime", "release", "gate"]:
            print(f"\n=== {name}", flush=True)
            steps[name](s)
        print("\n=== promote", flush=True)
        step_promote(s, args.percent)
    elif args.step == "promote":
        step_promote(s, args.percent)
    elif args.step == "destroy":
        step_destroy(s, purge_buckets=args.purge_buckets, yes=args.yes)
    else:
        steps[args.step](s)


if __name__ == "__main__":
    sys.exit(main())
