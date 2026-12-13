"""Reconstruct what an agent did from the local span file (written by platform_kit.telemetry).

    uv run scripts/traces.py                 # latest trace that ran an agent, as an indented tree
    uv run scripts/traces.py --brief         # ...without A2A SDK internals and ASGI send/receive spans
    uv run scripts/traces.py --list          # one line per trace: id, start, spans, root span
    uv run scripts/traces.py --all           # every trace
    uv run scripts/traces.py --trace <id>    # one trace (first characters are enough)
    uv run scripts/traces.py --clear         # delete the span file
"""
from __future__ import annotations

import argparse
import json
import os
import time
from collections import defaultdict
from pathlib import Path

from _common import ROOT, load_dotenv

KEY_ATTRS = ("gen_ai.operation.name", "gen_ai.agent.name", "gen_ai.tool.name", "gen_ai.request.model",
             "gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens", "gen_ai.conversation.id",
             "http.route", "http.status_code", "url.full")
# Spans that --brief hides: the a2a SDK's own queue/dispatch spans and per-message ASGI send/receive spans.
NOISE_PREFIXES = ("a2a.server.", "a2a.client.", "fastapi.dependencies")
NOISE_SUFFIXES = (" http send", " http receive")


def noisy(span: dict) -> bool:
    return span["name"].startswith(NOISE_PREFIXES) or span["name"].endswith(NOISE_SUFFIXES)


def ran_agent(spans: list[dict]) -> bool:
    return any(s["name"].startswith(("invoke_agent", "invoke_workflow")) for s in spans)


def load(path: Path) -> list[dict]:
    if not path.exists():
        raise SystemExit(f"no spans at {path}. Run something with telemetry first (lesson 8+).")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def print_trace(spans: list[dict], brief: bool = False) -> None:
    total = len(spans)
    if brief:  # drop noise, then re-parent its children to the nearest kept ancestor
        parents = {s["span_id"]: s["parent_id"] for s in spans}
        kept = {s["span_id"] for s in spans if not noisy(s)}

        def kept_parent(pid: str | None) -> str | None:
            while pid is not None and pid in parents and pid not in kept:
                pid = parents[pid]
            return pid

        spans = [{**s, "parent_id": kept_parent(s["parent_id"])} for s in spans if s["span_id"] in kept]
    by_id = {s["span_id"]: s for s in spans}
    children = defaultdict(list)
    roots = []
    for s in sorted(spans, key=lambda s: s["start_ns"]):
        (children[s["parent_id"]] if s["parent_id"] in by_id else roots).append(s)
    t0 = min(s["start_ns"] for s in spans)

    def show(s: dict, depth: int) -> None:
        ms = (s["end_ns"] - s["start_ns"]) / 1e6
        offset = (s["start_ns"] - t0) / 1e6
        attrs = ", ".join(f"{k.split('.')[-1]}={s['attributes'][k]}" for k in KEY_ATTRS if k in s["attributes"])
        flag = "" if s["status"] in ("UNSET", "OK") else f"  [{s['status']}]"
        print(f"{offset:9.1f}ms {ms:8.1f}ms  {'  ' * depth}{s['name']}  ({s['service']}){flag}"
              + (f"\n{'':22}{'  ' * depth}  {attrs}" if attrs else ""))
        for c in children[s["span_id"]]:
            show(c, depth + 1)

    shown = f"{len(spans)} of {total} spans" if brief else f"{total} spans"
    print(f"trace {spans[0]['trace_id']}  ({shown})")
    for r in roots:
        show(r, 0)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", default=os.getenv("TRACE_FILE") or load_dotenv().get("TRACE_FILE")
                    or ".traces/spans.jsonl")
    ap.add_argument("--trace")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--list", action="store_true", help="one line per trace")
    ap.add_argument("--brief", action="store_true", help="hide A2A SDK internals and ASGI send/receive spans")
    ap.add_argument("--clear", action="store_true")
    args = ap.parse_args()
    path = Path(args.file) if Path(args.file).is_absolute() else ROOT / args.file
    if args.clear:
        path.unlink(missing_ok=True)
        print(f"cleared {path}")
        return
    traces: dict[str, list[dict]] = defaultdict(list)
    for s in load(path):
        traces[s["trace_id"]].append(s)
    ordered = sorted(traces.values(), key=lambda ss: min(s["start_ns"] for s in ss))
    if args.list:
        for spans in ordered:
            root = min(spans, key=lambda s: s["start_ns"])
            started = time.strftime("%H:%M:%S", time.localtime(root["start_ns"] / 1e9))
            print(f"{spans[0]['trace_id']}  {started}  {len(spans):5} spans  {root['name']} ({root['service']})"
                  + ("" if ran_agent(spans) else "  [no agent]"))
        return
    if args.trace:
        ordered = [t for t in ordered if t[0]["trace_id"].startswith(args.trace)]
    elif not args.all:  # the newest trace that ran an agent, not MCP/A2A housekeeping such as a session init
        ordered = ([t for t in ordered if ran_agent(t)] or ordered)[-1:]
    for spans in ordered:
        print_trace(spans, args.brief)
        print()


if __name__ == "__main__":
    main()
