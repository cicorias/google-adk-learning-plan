"""Set up a Google Cloud project for Vertex (SETUP.md option A): gcloud login, project, billing check,
Vertex AI API, Application Default Credentials and their quota project, then .env.

    uv run scripts/gcloud_setup.py [--project ID] [--force-login] [--no-env]

The project comes from --project, else GOOGLE_CLOUD_PROJECT (environment, then .env), else gcloud's
configured project, else a prompt. Logins are skipped when credentials already work (--force-login redoes them).
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys

from _common import ROOT, load_dotenv, need, run

GCLOUD: str = ""


def gcloud(*args: str, check: bool = True) -> int:
    return run([GCLOUD, *args], check=check)


def gcloud_out(*args: str) -> str:
    """Run gcloud quietly; stdout on success, '' on failure."""
    proc = subprocess.run([GCLOUD, *args], capture_output=True, text=True)
    return proc.stdout.strip() if proc.returncode == 0 else ""


def resolve_project(arg: str | None) -> str:
    env = {**load_dotenv(), **os.environ}
    project = arg or env.get("GOOGLE_CLOUD_PROJECT") or gcloud_out("config", "get-value", "project")
    if sys.stdin.isatty():
        answer = input(f"Google Cloud project ID [{project}]: " if project else "Google Cloud project ID: ").strip()
        project = answer or project
    if not project:
        raise SystemExit("no project: pass -- --project ID, or set GOOGLE_CLOUD_PROJECT in .env")
    if not re.fullmatch(r"[a-z][a-z0-9-]{4,28}[a-z0-9]", project):
        raise SystemExit(f"{project!r} doesn't look like a project ID (the ID, not the display name)")
    return project


def update_env(project: str) -> None:
    """Set GOOGLE_CLOUD_PROJECT and GOOGLE_GENAI_USE_ENTERPRISE=true in .env, keeping everything else."""
    path = ROOT / ".env"
    if not path.exists():
        example = ROOT / ".env.example"
        path.write_text(example.read_text(encoding="utf-8") if example.exists() else "", encoding="utf-8")
    want = {"GOOGLE_CLOUD_PROJECT": project, "GOOGLE_GENAI_USE_ENTERPRISE": "true"}
    lines = path.read_text(encoding="utf-8").splitlines()
    for key, value in want.items():
        live = [i for i, line in enumerate(lines) if re.match(rf"\s*(?:export\s+)?{key}\s*=", line)]
        commented = [i for i, line in enumerate(lines) if re.match(rf"\s*#\s*(?:export\s+)?{key}\s*=", line)]
        if live:  # set every live line (the last one wins when .env is loaded)
            for i in live:
                lines[i] = f"{key}={value}"
        elif commented:  # uncomment the first example line
            lines[commented[0]] = f"{key}={value}"
        else:
            lines.append(f"{key}={value}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"== .env: GOOGLE_CLOUD_PROJECT={project}, GOOGLE_GENAI_USE_ENTERPRISE=true")
    if load_dotenv(path).get("GOOGLE_API_KEY"):
        print("   note: GOOGLE_API_KEY is set in .env and wins over Vertex; clear it to use this project")


def main() -> None:
    global GCLOUD
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--project", help="Google Cloud project ID (default: GOOGLE_CLOUD_PROJECT or prompt)")
    parser.add_argument("--force-login", action="store_true", help="redo gcloud and ADC logins even if valid")
    parser.add_argument("--no-env", action="store_true", help="don't write the project into .env")
    args = parser.parse_args()
    GCLOUD = need("gcloud", "Run: mise install")

    print("== 1/6 gcloud login")
    account = gcloud_out("auth", "list", "--filter=status:ACTIVE", "--format=value(account)")
    if account and not args.force_login:
        print(f"   already logged in as {account} (--force-login to redo)")
    else:
        gcloud("auth", "login")

    project = resolve_project(args.project)

    print(f"== 2/6 set project {project}")
    gcloud("config", "set", "project", project)

    print("== 3/6 billing")
    billing = gcloud_out("billing", "projects", "describe", project, "--format=value(billingEnabled)")
    if billing.lower() == "true":
        print("   billing enabled")
    elif billing:
        raise SystemExit(f"billing is not enabled on {project}: link a billing account in the console (SETUP.md)")
    else:
        print("   !! couldn't read billing status (no billing permission?); continuing")

    print("== 4/6 enable Vertex AI API")
    gcloud("services", "enable", "aiplatform.googleapis.com", "--project", project)

    print("== 5/6 Application Default Credentials")
    if gcloud_out("auth", "application-default", "print-access-token") and not args.force_login:
        print("   ADC already valid (--force-login to redo)")
    else:
        gcloud("auth", "application-default", "login")

    print("== 6/6 ADC quota project")
    gcloud("auth", "application-default", "set-quota-project", project)

    if not args.no_env:
        update_env(project)
    print("\ndone. Next: mise run doctor, then mise run chat -- 1")


if __name__ == "__main__":
    main()
