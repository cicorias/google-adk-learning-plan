"""Generate per-lesson `start`/`solution` trees and the full final solution from the annotated source.

    uv run scripts/labs.py generate          # (re)build labs/day01..day10, labs/capstone and solution/
    uv run scripts/labs.py check             # fail if labs/ or solution/ is out of date with source/
    uv run scripts/labs.py list              # show lessons and their TODO counts

Markers (line comments, `#` syntax) inside source/ files:

    # @file N [nostart]       first line: file exists from lesson N (nostart: absent from lesson N's start)
    # @file N-M               file exists only in lessons N..M
    # @lab N [hint]           block introduced in lesson N
    # @lab N-M [hint]         block present only in lessons N..M (replaced later)
    # @lab N keep             block introduced in lesson N but given as-is in its start (no TODO)
    # @stub                   optional: what lesson N's *start* gets instead of the block
    #| code                   stub lines (the '#| ' prefix is removed)
    # @end

Files that can't hold comments (JSON) are registered in source/.labs.toml.
In lesson N's start, blocks from lesson N become `# TODO(lab N): hint` plus the stub.

Removing blocks can leave a lesson's imports out of order (or two `from x import` lines that belong together),
so every generated tree gets ruff's import sorting (`ruff check --select I --fix`) as a last step.
"""
from __future__ import annotations

import argparse
import filecmp
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from _common import CAPSTONE, DAYS, LABS, RUFF_CONFIG, SOLUTION, SOURCE, lab_dir_name, ruff

TEXT_SUFFIXES = {".py", ".yaml", ".yml", ".toml", ".txt", ".tf", ".cfg", ".ini", ".sh", ".env", ".example", ".md", ""}
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".adk", ".traces", ".terraform", "node_modules", ".venv"}
SKIP_FILES = {".labs.toml", ".terraform.lock.hcl"}

FILE_RE = re.compile(r"^\s*#\s*@file\s+(\d+)(?:-(\d+))?(\s+nostart)?\s*$")
LAB_RE = re.compile(r"^(\s*)#\s*@lab\s+(\d+)(?:-(\d+))?\s*(.*)$")
STUB_RE = re.compile(r"^\s*#\s*@stub\s*$")
END_RE = re.compile(r"^\s*#\s*@end\s*$")

LESSONS = {
    1: ("LlmAgent and multi-agent trees", "day-1-llmagent-and-multi-agent-trees"),
    2: ("Workflows", "day-2-workflows-graph-workflow-plus-legacy-workflow-agents"),
    3: ("Tools: function, OpenAPI, MCP, agent-as-tool", "day-3-tools-function-openapi-mcp-agent-as-tool"),
    4: ("A2A: exposing and consuming agents", "day-4-a2a-exposing-and-consuming-agents"),
    5: ("Sessions, state, memory and artifacts", "day-5-sessions-state-memory-and-artifacts"),
    6: ("Callbacks and plugins", "day-6-callbacks-and-plugins-guardrails-audit-runtime-knobs"),
    7: ("Auth", "day-7-auth-oauth-delegated-identity-service-accounts-entra-federation"),
    8: ("OpenTelemetry", "day-8-opentelemetry-reconstructing-what-an-agent-did"),
    9: ("Evaluation, safety and code-execution sandboxing", "day-9-evaluation-safety-and-code-execution-sandboxing"),
    10: ("Config-driven agents, model routing, deployment targets",
         "day-10-config-driven-agents-model-routing-and-deployment-targets"),
    11: ("Capstone: manifest-driven deploy to Cloud Run", "capstone-days-1112-manifest-driven-deploy-to-cloud-run"),
}


@dataclass
class Todo:
    path: str
    line: int
    hint: str


@dataclass
class Rendered:
    files: dict[str, str] = field(default_factory=dict)
    todos: list[Todo] = field(default_factory=list)


def _in_range(day: int, lo: int, hi: int | None) -> bool:
    return lo <= day and (hi is None or day <= hi)


def render_text(text: str, rel: str, day: int, variant: str, todos: list[Todo]) -> str | None:
    """Return the file content for (day, variant), or None if the file is absent."""
    lines = text.splitlines(keepends=True)
    if lines and (m := FILE_RE.match(lines[0])):
        lo, hi, nostart = int(m.group(1)), int(m.group(2)) if m.group(2) else None, bool(m.group(3))
        lines = lines[1:]
        present = _in_range(day, lo, hi) if variant == "solution" else (
            _in_range(day - 1, lo, hi) and _in_range(day, lo, hi)) or (lo == day and not nostart)
        if not present:
            return None
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        m = LAB_RE.match(line)
        if not m:
            if STUB_RE.match(line) or END_RE.match(line):
                raise SystemExit(f"{rel}:{i + 1}: stray marker")
            out.append(line)
            i += 1
            continue
        indent, lo = m.group(1), int(m.group(2))
        hi = int(m.group(3)) if m.group(3) else None
        hint = m.group(4).strip()
        keep = hint == "keep" or hint.startswith("keep ")
        if keep:
            hint = hint[4:].strip()
        body, stub, j, in_stub = [], [], i + 1, False
        while j < len(lines) and not END_RE.match(lines[j]):
            if LAB_RE.match(lines[j]) or FILE_RE.match(lines[j]):
                raise SystemExit(f"{rel}:{j + 1}: nested @lab blocks are not supported")
            if STUB_RE.match(lines[j]):
                in_stub = True
            elif in_stub:
                s = lines[j]
                stripped = s.lstrip()
                if not stripped.startswith("#|"):
                    raise SystemExit(f"{rel}:{j + 1}: stub lines must start with '#|'")
                lead = s[: len(s) - len(stripped)]
                content = stripped[2:]
                content = content[1:] if content.startswith(" ") else content
                stub.append(lead + content if content.strip() else "\n")
            else:
                body.append(lines[j])
            j += 1
        if j >= len(lines):
            raise SystemExit(f"{rel}:{i + 1}: @lab without @end")
        if variant == "solution":
            if _in_range(day, lo, hi):
                out.extend(body)
        else:  # start
            if lo == day and keep:
                out.extend(body)
            elif lo == day:
                todo_line = len(out) + 1
                out.append(f"{indent}# TODO(lab {day}): {hint or 'implement this part'}\n")
                out.extend(stub)
                todos.append(Todo(rel, todo_line, hint or "implement this part"))
            elif lo < day and _in_range(day, lo, hi) and _in_range(day - 1, lo, hi):
                out.extend(body)
        i = j + 1
    return "".join(out)


def json_rules() -> dict[str, dict]:
    path = SOURCE / ".labs.toml"
    if not path.exists():
        return {}
    return tomllib.loads(path.read_text(encoding="utf-8")).get("files", {})


def render_tree(day: int, variant: str) -> Rendered:
    result = Rendered()
    rules = json_rules()
    for src in sorted(SOURCE.rglob("*")):
        if src.is_dir() or any(p in SKIP_DIRS for p in src.relative_to(SOURCE).parts):
            continue
        rel = src.relative_to(SOURCE).as_posix()
        if src.name in SKIP_FILES:
            continue
        if rel in rules:
            rule = rules[rel]
            lo, hi = int(rule["from"]), rule.get("to")
            nostart = rule.get("nostart", False)
            present = _in_range(day, lo, hi) if variant == "solution" else (
                (_in_range(day - 1, lo, hi) and _in_range(day, lo, hi)) or (lo == day and not nostart))
            if present:
                result.files[rel] = src.read_text(encoding="utf-8")
            continue
        if src.suffix not in TEXT_SUFFIXES and src.name not in {"Dockerfile", ".dockerignore", ".gcloudignore"}:
            raise SystemExit(f"{rel}: unknown file type; register it in source/.labs.toml")
        content = render_text(src.read_text(encoding="utf-8"), rel, day, variant, result.todos)
        if content is not None:
            result.files[rel] = content
    return result


def lesson_readme(day: int, start: Rendered) -> str:
    title, anchor = LESSONS[day]
    label = "Capstone" if day == CAPSTONE else f"Day {day}"
    arg = "capstone" if day == CAPSTONE else str(day)
    todos = "\n".join(f"- [ ] `{t.path}:{t.line}` {t.hint}" for t in start.todos) or "- (none)"
    return f"""# {label}: {title}

Read the lesson first: [plan section](../../adk-learning-plan/README.md#{anchor}).
Background facts and gotchas: [TIPS.md](../../TIPS.md).

| Folder | What it is |
|---|---|
| `start/` | Yesterday's solution with today's parts removed. Work here. |
| `solution/` | The reference answer for today. |

## Tasks (TODOs in `start/`)

{todos}

## Commands

```bash
mise run test -- {arg} --start         # today's tests fail until the TODOs are done
mise run web -- {arg} --start          # adk web on your start tree
mise run test -- {arg}                 # reference solution passes
mise run diff -- {arg}                 # what changed between start and solution
```

> Generated by `scripts/labs.py` from `source/`. Don't edit by hand: changes are overwritten.
"""


def write_tree(dest: Path, rendered: Rendered) -> None:
    for rel, content in rendered.files.items():
        p = dest / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")


def generate(dest_root: Path, solution_dest: Path | None = None) -> dict[int, tuple[Rendered, Rendered]]:
    out = {}
    for day in DAYS:
        start, sol = render_tree(day, "start"), render_tree(day, "solution")
        base = dest_root / lab_dir_name(day)
        write_tree(base / "start", start)
        write_tree(base / "solution", sol)
        (base / "README.md").write_text(lesson_readme(day, start), encoding="utf-8")
        out[day] = (start, sol)
    (dest_root / "README.md").write_text(labs_index(out), encoding="utf-8")
    if solution_dest is not None:
        write_tree(solution_dest, out[CAPSTONE][1])
    sort_imports([dest_root] + ([solution_dest] if solution_dest is not None else []))
    return out


def sort_imports(paths: list[Path]) -> None:
    """Apply ruff's isort fixes to generated trees, so every lesson's imports are sorted as ruff expects."""
    cmd = [*ruff(), "check", *RUFF_CONFIG, "--select", "I", "--fix-only", "--quiet", *map(str, paths)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"ruff import sorting failed (run `uv sync`?):\n{proc.stderr or proc.stdout}")


def labs_index(out: dict[int, tuple[Rendered, Rendered]]) -> str:
    def label(d: int) -> str:
        return "Capstone" if d == CAPSTONE else f"Day {d}"

    rows = "\n".join(f"| [{label(d)}]({lab_dir_name(d)}/README.md) | {LESSONS[d][0]} | {len(s.todos)} |"
                     for d, (s, _) in out.items())
    return f"""# Labs

Each lesson has a `start/` (work here) and a `solution/` (the reference answer). Everything in this folder is
generated from the annotated [`../source/`](../source/) by `mise run labs:generate`, together with
[`../solution/`](../solution/), the full final solution.

| Lesson | Topic | TODOs |
|---|---|---|
{rows}

The running sample is an automotive warranty claim desk: a mock dealer management system (DMS) over MCP, a
shared parts-lookup agent over A2A, and platform-owned plugins for policy, audit and telemetry. All names, VINs,
part numbers and endpoints are fictitious.
"""


def cmd_generate(_: argparse.Namespace) -> None:
    if LABS.exists():
        for child in LABS.iterdir():
            if child.is_dir():
                shutil.rmtree(child)
    LABS.mkdir(exist_ok=True)
    if SOLUTION.exists():
        shutil.rmtree(SOLUTION)
    out = generate(LABS, SOLUTION)
    total = sum(len(s.todos) for s, _ in out.values())
    print(f"generated {len(out)} lessons under labs/ ({total} TODOs) and the full solution in solution/")


def _dir_diff(a: Path, b: Path) -> list[str]:
    cmp = filecmp.dircmp(a, b, ignore=list(SKIP_DIRS))
    issues = [f"only in generated: {x}" for x in cmp.left_only] + [f"only in labs/: {x}" for x in cmp.right_only]
    _, mismatch, errors = filecmp.cmpfiles(a, b, cmp.common_files, shallow=False)
    issues += [f"differs: {x}" for x in mismatch + errors]
    for sub in cmp.common_dirs:
        issues += [f"{sub}/{x}" for x in _dir_diff(a / sub, b / sub)]
    return issues


def cmd_check(_: argparse.Namespace) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        generate(Path(tmp) / "labs", Path(tmp) / "solution")
        issues = _dir_diff(Path(tmp) / "labs", LABS) if LABS.exists() else ["labs/ missing"]
        issues += [f"solution/{i}" for i in (_dir_diff(Path(tmp) / "solution", SOLUTION)
                                              if SOLUTION.exists() else ["missing"])]
    if issues:
        print("labs/ or solution/ is out of date with source/. Run: mise run labs:generate", file=sys.stderr)
        for i in issues[:40]:
            print("  " + i, file=sys.stderr)
        raise SystemExit(1)
    print("labs/ and solution/ are in sync with source/")


def cmd_list(_: argparse.Namespace) -> None:
    for day in DAYS:
        start = render_tree(day, "start")
        print(f"{lab_dir_name(day):9} {len(start.todos):3} TODOs  {LESSONS[day][0]}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("generate").set_defaults(fn=cmd_generate)
    sub.add_parser("check").set_defaults(fn=cmd_check)
    sub.add_parser("list").set_defaults(fn=cmd_list)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
