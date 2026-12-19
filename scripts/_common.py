"""Shared helpers for the ./scripts/*.py tasks (stdlib only, cross-platform)."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "source"        # annotated authoring tree (edit here)
SOLUTION = ROOT / "solution"    # generated: the full final solution (clean, runnable)
LABS = ROOT / "labs"
CAPSTONE = 11
DAYS = list(range(1, CAPSTONE + 1))


def lab_dir_name(day: int) -> str:
    return "capstone" if day == CAPSTONE else f"day{day:02d}"


def parse_day(value: str | int) -> int:
    """Accepts 3, '03', 'day03', 'capstone', 'final'. Returns 1..11 (or 0 for the full solution)."""
    v = str(value).strip().lower()
    if v in {"final", "full", "solution", "0"}:
        return 0
    if v in {"capstone", "cap", "11"}:
        return CAPSTONE
    v = v.removeprefix("day")
    day = int(v)
    if day not in DAYS:
        raise SystemExit(f"day must be 1..{CAPSTONE} (or 'capstone' / 'final'), got {value!r}")
    return day


def tree_for(day: int, variant: str = "solution") -> Path:
    """Path to a code tree: the full solution (day 0) or a generated lab variant."""
    if day == 0:
        return SOLUTION
    if variant not in {"start", "solution"}:
        raise SystemExit("variant must be 'start' or 'solution'")
    path = LABS / lab_dir_name(day) / variant
    if not path.exists():
        raise SystemExit(f"{path.relative_to(ROOT)} not found. Run: mise run labs:generate")
    return path


def load_dotenv(path: Path | None = None) -> dict[str, str]:
    """Minimal .env loader: KEY=VALUE lines, # comments, optional quotes. Never overrides real env."""
    path = path or ROOT / ".env"
    loaded: dict[str, str] = {}
    if not path.exists():
        return loaded
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip().removeprefix("export ").strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
            value = value[1:-1]
        loaded[key] = value
    return loaded


def tree_env(tree: Path, extra: dict[str, str] | None = None) -> dict[str, str]:
    """Environment for running code inside a tree: .env + PYTHONPATH(tree, tree/agents)."""
    env = {**load_dotenv(), **os.environ}
    paths = [str(tree), str(tree / "agents")]
    if env.get("PYTHONPATH"):
        paths.append(env["PYTHONPATH"])
    env["PYTHONPATH"] = os.pathsep.join(paths)
    env.setdefault("PYTHONUTF8", "1")
    if extra:
        env.update(extra)
    return env


def run(cmd: list[str], *, cwd: Path | None = None, env: dict[str, str] | None = None,
        check: bool = True) -> int:
    print("$", " ".join(str(c) for c in cmd), flush=True)
    proc = subprocess.run([str(c) for c in cmd], cwd=cwd, env=env)
    if check and proc.returncode != 0:
        raise SystemExit(proc.returncode)
    return proc.returncode


RETRY_ATTEMPTS = 4


def run_retried(cmd: list[str], what: str, env: dict[str, str] | None = None) -> int:
    """Run cmd in ROOT up to RETRY_ATTEMPTS times: lagging package mirrors fail on files they haven't cached yet."""
    rc = 1
    for attempt in range(1, RETRY_ATTEMPTS + 1):
        rc = run(cmd, cwd=ROOT, env=env, check=False)
        if rc == 0 or attempt == RETRY_ATTEMPTS:
            return rc
        delay = 2 * attempt
        print(f"   {what} failed (exit {rc}); retrying in {delay}s ({attempt + 1}/{RETRY_ATTEMPTS})", file=sys.stderr)
        time.sleep(delay)
    return rc


def need(tool: str, hint: str) -> str:
    path = shutil.which(tool)
    if not path:
        raise SystemExit(f"'{tool}' not found on PATH. {hint}")
    return path


def py() -> list[str]:
    """Run Python inside the uv project environment."""
    return ["uv", "run", "--no-sync", "python"]


def adk() -> list[str]:
    return ["uv", "run", "--no-sync", "adk"]


def ruff() -> list[str]:
    """ruff from the dev group, always with the repo's config (also for trees rendered into a temp dir)."""
    return ["uv", "run", "--no-sync", "ruff"]


RUFF_CONFIG = ["--config", str(ROOT / "pyproject.toml")]


def die(msg: str, code: int = 1) -> None:
    print(msg, file=sys.stderr)
    raise SystemExit(code)
