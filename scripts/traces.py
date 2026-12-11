"""Reconstruct what an agent did from the local span file (written by platform_kit.telemetry).

    uv run scripts/traces.py                 # latest trace as an indented tree
    uv run scripts/traces.py --all           # every trace
    uv run scripts/traces.py --trace <id>    # one trace (first characters are enough)
    uv run scripts/traces.py --clear         # delete the span file
"""
from __future__ import annotations

import argparse
import json
import os
from collections import defaultdict
from pathlib import Path

from _common import ROOT, load_dotenv

KEY_ATTRS = ("gen_ai.operation.name", "gen_ai.agent.name", "gen_ai.tool.name", "gen_ai.request.model",
             "gen_ai.usage.input_tokens", "gen_ai.usage.output_tokens", "gen_ai.conversation.id",
             "http.route", "http.status_code", "url.full")


def load(path: Path) -> list[dict]:
    if not path.exists():
        raise SystemExit(f"no spans at {path}. Run something with telemetry first (lesson 8+).")
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def print_trace(spans: list[dict]) -> None:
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

    print(f"trace {spans[0]['trace_id']}  ({len(spans)} spans)")
    for r in roots:
        show(r, 0)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", default=os.getenv("TRACE_FILE") or load_dotenv().get("TRACE_FILE")
                    or ".traces/spans.jsonl")
    ap.add_argument("--trace")
    ap.add_argument("--all", action="store_true")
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
    if args.trace:
        ordered = [t for t in ordered if t[0]["trace_id"].startswith(args.trace)]
    elif not args.all:
        ordered = ordered[-1:]
    for spans in ordered:
        print_trace(spans)
        print()


if __name__ == "__main__":
    main()
