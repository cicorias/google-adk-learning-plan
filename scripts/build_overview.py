"""Build the overview PDF: the learning plan, the sample architecture, and local and Google Cloud deployment.

    uv run scripts/build_overview.py            # docs/overview/overview.html + docs/adk-learning-plan-overview.pdf
    uv run scripts/build_overview.py --html     # HTML only (no browser needed)

The diagrams are drawn in code (scripts/sketch.py) in a hand-drawn whiteboard style. The PDF is printed by a
headless Chrome, Chromium or Edge; set CHROME=/path/to/browser if none is found on PATH.
Stdlib only. The content summarises adk-learning-plan/README.md and docs/: update it when those change.
"""
from __future__ import annotations

import argparse
import html
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from sketch import Sketch

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "docs" / "overview"
HTML_OUT = OUT_DIR / "overview.html"
PDF_OUT = ROOT / "docs" / "adk-learning-plan-overview.pdf"
FONTS = OUT_DIR / "fonts"

TITLE = "Google ADK Zero-to-Hero: learning plan and reference architecture"
VERIFIED = "google-adk 2.16.1 · Python 3.14 · verified 2026-12-10"


# ================================================================================================ diagrams
def d_cover() -> Sketch:
    s = Sketch(1000, 240, seed=3, label="Use case team, platform and Google Cloud")
    s.box(20, 50, 270, 140, "Use-case team", ["agent tree, prompts,", "manifest, eval cases"], "green",
          kicker="writes")
    s.box(365, 50, 270, 140, "Platform kit", ["policy, audit, identity,", "telemetry, model routing"], "blue",
          kicker="injects")
    s.box(710, 50, 270, 140, "Google Cloud", ["Cloud Run, Gemini,", "Agent Runtime, Trace"], "orange",
          kicker="runs on")
    s.arrow([(290, 120), (365, 120)])
    s.arrow([(635, 120), (710, 120)])
    return s


def d_roadmap() -> Sketch:
    s = Sketch(1000, 520, seed=11, label="Ten-day roadmap and capstone")
    days = [
        ("Day 1", "LlmAgent & agent trees", "the warranty desk", "blue"),
        ("Day 2", "Graph workflows", "claim adjudication", "blue"),
        ("Day 3", "Tools: function, OpenAPI, MCP", "DMS + labor tools", "teal"),
        ("Day 4", "A2A agents", "shared parts agent", "teal"),
        ("Day 5", "Sessions, state, memory", "artifacts + memory", "purple"),
        ("Day 6", "Callbacks & plugins", "audit, policy, PII", "red"),
        ("Day 7", "Auth & identity", "OAuth, service accounts", "red"),
        ("Day 8", "OpenTelemetry", "one trace per claim", "orange"),
        ("Day 9", "Evaluation & safety", "eval sets, sandboxing", "orange"),
        ("Day 10", "Config, models, targets", "YAML agents, routing", "green"),
    ]
    groups = [
        ("Build agents", 0, 2, "blue"), ("Connect", 2, 4, "teal"), ("Remember", 4, 5, "purple"),
        ("Govern", 5, 7, "red"), ("Observe & assure", 7, 9, "orange"), ("Platformise", 9, 10, "green"),
    ]
    bw, bh, gap, gpad, ggap = 165, 118, 16, 12, 22
    xs: dict[int, float] = {}
    rows = {0: 48, 1: 248}
    cursor = {0: 12.0, 1: 12.0}
    for gname, a, b, color in groups:
        row = 0 if a < 5 else 1
        n = b - a
        gx, gw = cursor[row], gpad * 2 + n * bw + (n - 1) * gap
        cursor[row] += gw + ggap
        s.group(gx, rows[row] - 36, gw, bh + 50, gname, color)
        for k in range(n):
            i = a + k
            xs[i] = gx + gpad + k * (bw + gap)
            kicker, title, built, c = days[i]
            s.box(xs[i], rows[row], bw, bh, title, ["~" + built], c, kicker=kicker)
    for i in range(9):
        if i == 4:
            continue
        r = rows[0] if i < 5 else rows[1]
        s.arrow([(xs[i] + bw, r + bh / 2), (xs[i + 1], r + bh / 2)])
    # wrap from day 5 to day 6
    x5, x6 = xs[4] + bw / 2, xs[5] + bw / 2
    s.arrow([(x5, rows[0] + bh), (x5, 196), (x6, 196), (x6, rows[1])])
    cap_x, cap_w = 150, 640
    s.box(cap_x, 432, cap_w, 76, "Capstone (days 11–12): manifest → eval gate → canary on Cloud Run",
          ["~one onboarding bundle becomes a governed, traced, private service"], "ink", kicker="Put it together")
    x10 = xs[9] + bw / 2
    s.arrow([(x10, rows[1] + bh), (x10, 470), (cap_x + cap_w, 470)])
    return s


def d_daily_loop() -> Sketch:
    s = Sketch(1000, 260, seed=5, label="The daily lab loop")
    steps = [
        ("1 · Read", ["the day's plan section", "and linked docs"], "blue"),
        ("2 · Run tests", ["`mise run test`", "`-- N --start`", "~they fail at first"], "orange"),
        ("3 · Build", ["finish the TODOs in", "`labs/dayNN/start`"], "green"),
        ("4 · Try it", ["`mise run web`", "`-- N --start`", "~ADK dev UI"], "purple"),
        ("5 · Compare", ["`mise run diff`", "`-- N`", "~quiz + platform notes"], "teal"),
    ]
    w, gap, x0 = 172, 25, 12
    for i, (t, lines, c) in enumerate(steps):
        x = x0 + i * (w + gap)
        s.box(x, 20, w, 136, t, lines, c)
        if i:
            s.arrow([(x - gap, 88), (x, 88)])
    last = x0 + 4 * (w + gap) + w / 2
    first = x0 + w / 2
    s.arrow([(last, 156), (last, 205), (first, 205), (first, 156)],
            label="next day: its start tree already contains today's solution", at=((first + last) / 2, 236))
    return s


def d_system() -> Sketch:
    s = Sketch(1000, 720, seed=21, label="Logical architecture of the warranty claim sample")
    s.actor(58, 72, "Service advisor")
    s.actor(58, 380, "Adjuster")
    s.group(124, 14, 488, 480, "Use case: warranty-claim (tenant oem-na)", "green")
    s.box(214, 60, 310, 100, "warranty_desk", ["conversational LlmAgent", "~what the advisor talks to"], "green")
    subs = [(140, "claim_intake", "sub-agent: extracts the claim"),
            (297, "coverage_\nexplainer", "agent used as a tool"),
            (454, "labor_\nestimator", "tool + code executor")]
    for x, t, d in subs:
        s.box(x, 218, 145, 118, t, ["~" + d], "green", pad=8)
        s.arrow([(369, 160), (x + 72, 218)])
    s.box(214, 376, 310, 100, "claim_flow", ["deterministic graph workflow", "~pauses for a person; reads DMS "
          "data in-process"], "blue")
    s.arrow([(94, 110), (214, 110)])
    s.arrow([(94, 426), (214, 426)])
    s.group(660, 14, 330, 480, "Shared platform services", "gray")
    svc = [
        (58, "DMS (mock)", "MCP server :8100", "db", "gray"),
        (162, "Labor times API", "REST + OpenAPI :8300", "db", "gray"),
        (266, "parts_lookup agent", "A2A :8200, calls Gemini", "rect", "purple"),
        (380, "OEM claims (mock)", "OAuth bearer :8400", "db", "gray"),
    ]
    trunk = 636
    s.arrow([(524, 100), (trunk, 100)], head=None)
    for y, t, d, shape, c in svc:
        s.box(748, y, 225, 92, t, ["~" + d], c, shape=shape)
    labels = ["MCP", "OpenAPI", "A2A", "OAuth\n(optional)"]
    for (y, _, _, shape, _), lab in zip(svc, labels, strict=True):
        cy = y + 46 + (8 if shape == "db" else 0)
        s.arrow([(trunk, 100), (trunk, cy), (748, cy)], label=lab, at=(692, cy - 8 - (14 if "\n" in lab else 0)),
                dash=lab.startswith("OAuth"))
    s.group(124, 528, 866, 184, "platform_kit: wraps every App (owned by the platform team)", "blue")
    kit = [("Plugins", ["audit, claim ceiling,", "PII redaction, retry,", "global instruction"]),
           ("Model routing", ["fast / reasoning class", "→ a concrete Gemini", "or Claude model"]),
           ("Telemetry", ["OpenTelemetry to", "JSONL, OTLP or", "Cloud Trace"]),
           ("Identity + manifest", ["tenant headers,", "service accounts,", "manifest → App"])]
    for i, (t, lines) in enumerate(kit):
        s.box(140 + i * 212, 566, 198, 130, t, lines, "blue")
    s.arrow([(369, 528), (369, 494)], dash=True, color="#1c64d6")
    s.text(380, 516, "wraps", "small", "#1c64d6", anchor="start", layer=4, halo=True)
    return s


def d_ownership() -> Sketch:
    s = Sketch(1000, 470, seed=31, label="Who owns what: use-case team versus platform")
    s.group(10, 10, 360, 450, "Use-case team writes", "green")
    s.group(630, 10, 360, 450, "Platform injects and owns", "blue")
    left = [("Agent tree & instructions", "sub-agents, prompts, schemas"),
            ("Manifest choices", "catalog refs, model class, guardrails"),
            ("Domain callbacks", "e.g. reject a malformed VIN"),
            ("Functional eval cases", "what 'good' looks like"),
            ("Business data & rules", "coverage plans, thresholds")]
    right = [("Tool endpoints & secrets", "catalog.yaml, Secret Manager"),
             ("Plugins: audit, policy, PII", "run first, can veto"),
             ("Model routing", "class → concrete model"),
             ("Telemetry & identity", "OTel, one SA per service"),
             ("Infra & promotion gate", "Terraform, eval gate, canary")]
    for i, (t, d) in enumerate(left):
        s.box(30, 48 + i * 81, 320, 68, t, ["~" + d], "green")
    for i, (t, d) in enumerate(right):
        s.box(650, 48 + i * 81, 320, 68, t, ["~" + d], "blue")
    s.box(415, 110, 170, 120, "Platform loader", ["validate manifest,", "build the App"], "ink")
    s.box(415, 300, 170, 110, "Running App", ["one per tenant", "and use case"], "orange")
    s.arrow([(350, 170), (415, 170)], label="bundle", at=(382, 160))
    s.arrow([(650, 170), (585, 170)], label="inject", at=(618, 160))
    s.arrow([(500, 230), (500, 300)])
    return s


def d_guardrails() -> Sketch:
    s = Sketch(1000, 350, seed=41, label="What happens when the model asks to submit a claim")
    y, h = 30, 150
    cy = y + h / 2
    s.box(4, cy - 50, 126, 100, "Model asks", ["`submit_claim`"], "gray", pad=4)
    s.box(150, cy - 50, 116, 100, "Audit", ["~logs every call"], "blue", kicker="plugin", pad=8)
    s.box(286, y, 196, h, "> $5,000?", [], "blue", shape="diamond", kicker="ceiling plugin")
    s.box(502, y, 176, h, "VIN valid?", [], "green", shape="diamond", kicker="agent callback")
    s.box(698, y, 176, h, "> $1,000?", [], "orange", shape="diamond", kicker="confirm")
    s.box(890, cy - 50, 106, 100, "Tool runs", ["~claim saved"], "green", pad=6)
    s.arrow([(130, cy), (150, cy)])
    s.arrow([(266, cy), (286, cy)])
    s.arrow([(482, cy), (502, cy)], label="no", at=(492, cy - 10))
    s.arrow([(678, cy), (698, cy)], label="yes", at=(688, cy - 10))
    s.arrow([(874, cy), (890, cy)], label="no", at=(882, cy - 10))
    s.box(294, 230, 180, 96, "Blocked", ["~policy error; the", "~tool never runs"], "red")
    s.box(500, 230, 180, 96, "Rejected", ["~'not a valid VIN'"], "red")
    s.box(696, 230, 180, 96, "Pause", ["~advisor must approve"], "orange")
    s.arrow([(384, y + h), (384, 230)], label="yes", at=(406, 212))
    s.arrow([(590, y + h), (590, 230)], label="no", at=(608, 212))
    s.arrow([(786, y + h), (786, 230)], label="yes", at=(808, 212))
    s.arrow([(876, 278), (943, 278), (943, cy + 50)], label="approved", at=(920, 300))
    s.text(4, 344, "Blue: platform plugin (runs first, can veto) · Green: use-case code · Orange: tool "
           "confirmation", "small", "#6b7280", anchor="start")
    return s


def d_claim_flow() -> Sketch:
    s = Sketch(1000, 360, seed=51, label="claim_flow: the adjudication graph workflow")
    s.box(4, 128, 130, 92, "parse_claim", ["~the only LLM step"], "purple", pad=4)
    s.box(156, 128, 108, 92, "enrich", ["~VIN, history"], "blue")
    s.box(290, 40, 140, 88, "coverage check", ["~plan, years, miles"], "blue")
    s.box(290, 220, 140, 88, "fraud signals", ["~odometer, RO on file"], "blue")
    s.box(456, 128, 84, 92, "join", [], "gray")
    s.box(562, 104, 150, 140, "decide", [], "ink", shape="diamond")
    s.box(770, 14, 150, 72, "APPROVED", [], "green")
    s.box(770, 138, 150, 92, "Adjuster review", ["~workflow waits"], "orange")
    s.box(770, 270, 150, 72, "DENIED", ["~with the reason"], "red")
    s.arrow([(134, 174), (156, 174)])
    s.arrow([(264, 160), (276, 160), (276, 84), (290, 84)])
    s.arrow([(264, 188), (276, 188), (276, 264), (290, 264)])
    s.arrow([(430, 84), (444, 84), (444, 160), (456, 160)])
    s.arrow([(430, 264), (444, 264), (444, 188), (456, 188)])
    s.arrow([(540, 174), (562, 174)])
    s.arrow([(637, 104), (637, 50), (770, 50)], label="low risk, ≤ 50k mi", at=(705, 42))
    s.arrow([(712, 174), (770, 184)], label="else", at=(742, 170))
    s.arrow([(637, 244), (637, 306), (770, 306)], label="not covered", at=(705, 298))
    s.arrow([(920, 166), (962, 166), (962, 50), (920, 50)], label="approve", at=(962, 118), label_anchor="middle")
    s.arrow([(920, 204), (962, 204), (962, 306), (920, 306)], label="reject", at=(962, 262))
    s.text(290, 345, "coverage and fraud run in parallel", "small", "#6b7280", anchor="start")
    return s


def d_local() -> Sketch:
    s = Sketch(1000, 580, seed=61, label="Local deployment on a developer machine")
    s.group(10, 10, 740, 560, "Developer machine (everything on 127.0.0.1)", "gray")
    s.group(30, 50, 520, 310, "Terminal A: mise run services -- final --with-claim", "teal", fill=False)
    s.box(46, 124, 210, 150, "Claim service :8000", ["manifest-built App", "behind ADK's REST API"], "green")
    svc = [(86, "DMS :8100", "MCP server"), (154, "Parts :8200", "A2A agent"),
           (222, "Labor :8300", "REST + OpenAPI"), (290, "OEM :8400", "OAuth mock")]
    trunk = 296
    s.arrow([(256, 199), (trunk, 199)], head=None)
    for y, t, d in svc:
        s.box(336, y, 196, 60, t, ["~" + d], "gray", pad=6)
        s.arrow([(trunk, 199), (trunk, y + 30), (336, y + 30)])
    s.group(30, 380, 520, 170, "Terminal B: mise run web -- final --port 8080", "purple", fill=False)
    s.box(46, 416, 250, 118, "ADK dev UI (adk web)", ["~warranty_claim, claim_flow", "~and their YAML twins"],
          "purple")
    s.box(336, 462, 196, 72, "DMS child process", ["~MCP over stdio"], "gray", dash=True, pad=6)
    s.arrow([(296, 498), (336, 498)], dash=True)
    s.actor(650, 392, "You (browser)")
    s.arrow([(622, 432), (296, 432)], label=":8080", at=(460, 424))
    s.box(578, 96, 156, 150, "Local files", ["`.adk/`", "`.traces/`", "~sessions, spans"], "yellow", shape="db")
    s.arrow([(550, 170), (578, 170)], dash=True)
    s.arrow([(540, 380), (600, 246)], dash=True)
    s.box(818, 180, 172, 170, "Model", ["Gemini API key,", "or Vertex AI with", "gcloud ADC"], "orange",
          shape="round", kicker="external")
    s.arrow([(750, 265), (818, 265)], label="model\ncalls", at=(784, 236))
    return s


def d_cloud() -> Sketch:
    s = Sketch(1000, 640, seed=71, label="Google Cloud deployment")
    s.actor(62, 72, "Caller with run.invoker")
    s.group(150, 10, 840, 620, "Google Cloud project", "gray", fill=False)
    s.group(170, 50, 430, 370, "Cloud Run · us-central1 · all private", "blue")
    s.box(190, 86, 390, 104, "claim-oem-na-warranty-claim", ["manifest-built App, own service account",
          "~revisions: stable + 'canary' tag"], "green")
    svc = [(190, "dms", "MCP"), (322, "labor", "REST"), (454, "parts", "A2A + Gemini")]
    for x, t, d in svc:
        s.box(x, 254, 126, 76, t, ["~" + d], "gray")
        s.arrow([(x + 63, 190), (x + 63, 254)])
    s.text(385, 226, "ID token + tenant headers", "small", "#1c64d6", layer=4, halo=True)
    s.note(196, 348, 380, 56, ["traffic: stable 90% / canary 10% → 100%"])
    s.arrow([(96, 112), (190, 112)], label="ID token", at=(143, 102))
    s.group(625, 50, 345, 570, "Managed services", "orange")
    managed = [
        (86, "Gemini", "on Agent Platform (Vertex)", "round"),
        (180, "Agent Runtime", "sessions (+ Memory Bank)", "rect"),
        (274, "Cloud Storage", "artifacts (versioned), evals", "db"),
        (378, "Cloud Trace / Logging", "spans from all 4 services", "rect"),
    ]
    trunk = 612
    s.arrow([(580, 124), (trunk, 124)], head=None)
    for y, t, d, shape in managed:
        s.box(650, y, 300, 76, t, ["~" + d], "orange", shape=shape)
        cy = y + 38 + (8 if shape == "db" else 0)
        s.arrow([(trunk, 124), (trunk, cy), (650, cy)])
    s.box(650, 490, 300, 100, "Artifact Registry", ["~one image, five roles; every", "~service is deployed from it"],
          "orange", shape="db")
    s.group(170, 440, 430, 180, "Delivery (mise run deploy:all)", "purple")
    s.box(190, 482, 180, 116, "Terraform", ["~service accounts, IAM,", "~buckets, registry"], "purple")
    s.box(400, 482, 180, 116, "Cloud Build", ["~builds the image", "~from the repo"], "purple")
    s.arrow([(580, 546), (650, 546)], label="push", at=(615, 536))
    return s


def d_pipeline() -> Sketch:
    s = Sketch(1000, 350, seed=81, label="Delivery pipeline with an evaluation gate")
    steps = [(8, "validate", "schema + banned code"), (146, "infra", "terraform apply"),
             (284, "build", "Cloud Build"), (422, "release", "canary at 0%")]
    for x, t, d in steps:
        s.box(x, 30, 118, 100, t, ["~" + d], "purple", pad=6)
    for x, *_ in steps[1:]:
        s.arrow([(x - 20, 80), (x, 80)])
    s.box(562, 10, 156, 140, "eval gate", ["~3 runs"], "red", shape="diamond")
    s.arrow([(540, 80), (562, 80)])
    s.box(744, 30, 110, 100, "promote", ["~canary 10%"], "green", pad=6)
    s.box(880, 30, 110, 100, "promote", ["~100%"], "green", pad=6)
    s.arrow([(718, 80), (744, 80)])
    s.text(731, 68, "pass", "small", "#2b8a3e", layer=4, halo=True)
    s.arrow([(854, 80), (880, 80)])
    loop = [(880, 110, "observe", "Cloud Trace + audit log", "orange"),
            (700, 152, "new eval case", "from a bad conversation", "orange"),
            (522, 150, "change", "prompt, tool or model", "gray"),
            (344, 150, "offline tests", "scripted model, no network", "blue"),
            (166, 150, "live eval", "real model, adk eval", "blue")]
    for x, w, t, d, c in loop:
        s.box(x, 220, w, 104, t, ["~" + d], c, pad=8)
    s.arrow([(935, 130), (935, 220)])
    for x, *_ in loop[:-1]:
        s.arrow([(x, 272), (x - 26, 272)])
    s.arrow([(166, 272), (67, 272), (67, 130)], label="ship it", at=(112, 264))
    s.arrow([(640, 150), (640, 186), (597, 186), (597, 220)], color="#c92a2a")
    s.text(652, 196, "fail: canary keeps 0%", "small", "#c92a2a", anchor="start", layer=4, halo=True)
    return s


# ================================================================================================ content
def esc(s: str) -> str:
    return html.escape(s)


def figure(sk: Sketch, caption: str) -> str:
    return f'<figure>{sk.svg()}<figcaption>{caption}</figcaption></figure>'


def table(head: list[str], rows: list[list[str]], cls: str = "") -> str:
    th = "".join(f"<th>{h}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<table class="{cls}"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table>'


DISCLAIMER = (
    "The warranty-claim scenario and everything in it (organisations such as “OEM” or tenant “oem-na”, dealers, "
    "people, VINs, part numbers, prices, coverage plans, business rules and endpoints) is invented for teaching. "
    "<strong>Any resemblance to real systems, companies, products or business processes is coincidental.</strong> "
    "The material was written from public sources only: Google's public ADK and Google Cloud documentation, the "
    "open-source <code>google/adk-python</code> repository, and general, publicly available descriptions of how "
    "vehicle warranty and dealer service processes work across the industry. The repository contains no "
    "proprietary, confidential or non-public information from any organisation."
)


def build_html() -> tuple[str, list[str]]:
    Sketch.load_fonts(FONTS)
    sk = {name: fn() for name, fn in {
        "cover": d_cover, "roadmap": d_roadmap, "loop": d_daily_loop, "system": d_system,
        "owner": d_ownership, "guard": d_guardrails, "flow": d_claim_flow, "local": d_local, "cloud": d_cloud,
        "pipe": d_pipeline}.items()}
    warnings = [w for s in sk.values() for w in s.warnings]

    days = [
        ["1", "LlmAgent and multi-agent trees", "The warranty desk agent: instructions, state templates, "
         "structured output, sub-agents", "The platform builds the <code>App</code>; tenants never build "
         "a <code>Runner</code>"],
        ["2", "Graph workflows", "Claim adjudication as a deterministic graph with parallel checks and a "
         "human pause", "Keep regulated decisions in code; resumable flows need durable sessions"],
        ["3", "Tools: function, OpenAPI, MCP, agent-as-tool", "DMS lookups over MCP, labor times from an OpenAPI "
         "spec, a confirmed <code>submit_claim</code>", "Manifests name tools by catalog reference; the platform "
         "owns endpoints and headers"],
        ["4", "A2A: exposing and consuming agents", "A shared parts-lookup agent with an agent card, called over "
         "A2A", "Shared agents are platform services with SLOs and a reviewed card"],
        ["5", "Sessions, state, memory, artifacts", "State scopes, compaction, memory of past claims, versioned "
         "claim files", "Storage is a platform class; app names must be tenant-qualified"],
        ["6", "Callbacks and plugins", "Audit, claim ceiling, PII redaction, retry and global instruction "
         "plugins", "Plugins are the platform's enforcement point: they run first and can veto"],
        ["7", "Auth and identity", "A user-delegated OAuth call to a mock OEM API; service identities",
         "One identity per use case; carry the end user through every hop"],
        ["8", "OpenTelemetry", "One trace per claim across MCP and A2A; content kept out of spans",
         "Telemetry bootstrap ships in the base image; traces are not the audit log"],
        ["9", "Evaluation, safety, sandboxing", "An eval set with trajectory, rubric and simulated-user cases",
         "The eval gate is platform-run and declared in the manifest"],
        ["10", "Config-driven agents, model routing, targets", "YAML agents, model classes, fallback models",
         "Model choice is policy; Cloud Run per use case is the default target"],
        ["11–12", "Capstone", "Manifest → Cloud Run with plugins, tracing, eval gate and canary",
         "The acceptance criteria are the platform's definition of done"],
    ]

    gaps = [
        ["Tenant onboarding and lifecycle", "No tenant model, manifest or registry", "Your own control plane "
         "driven by a manifest; agents-cli templates; Terraform"],
        ["Progressive delivery", "No canary or automatic rollback", "Cloud Run revision tags and traffic splits; "
         "eval-gated promotion"],
        ["Non-repudiable audit", "Hook points only; stores are mutable", "Audit plugin → locked log bucket or "
         "WORM storage; signed hash chain (Cloud KMS)"],
        ["Credential vault", "In-memory or session-state credentials", "Custom credential service on "
         "Firestore/Spanner + KMS + Secret Manager"],
        ["End-user identity across hops", "No verified user context across agents", "Platform-signed context "
         "tokens in A2A metadata and MCP headers"],
        ["Quotas and chargeback", "Call limits and token metrics only", "Model gateway (Apigee or a proxy) with "
         "per-tenant quotas; billing labels"],
        ["Code isolation between tenants", "Plugins and callbacks share a process", "One service and service "
         "account per use case; VPC-SC; gVisor"],
        ["Eval operations", "<code>adk eval</code> and stored results", "BigQuery over results, dataset "
         "versioning, a human review queue"],
    ]

    recs = [
        "<strong>Default to one Cloud Run service per use case</strong>, with Agent Runtime sessions and memory by "
        "URI. Offer Agent Runtime as a managed fast lane and GKE for special cases.",
        "<strong>Put mandatory policy in platform plugins</strong> (audit, PII, spend caps, tool allowlists). "
        "Tenant callbacks are for domain rules only.",
        "<strong>Gate every promotion on evals</strong>: offline replay tests on every pull request, live "
        "<code>adk eval</code> runs before traffic moves, plus a platform baseline suite.",
        "<strong>Treat model choice as policy.</strong> Use-case teams pick a class (<code>fast</code>, "
        "<code>reasoning</code>); the platform maps it to a model per region, cost and residency.",
        "<strong>Give every service its own identity</strong> and never share a runtime service account across "
        "tenants. Keep prompts out of traces by default.",
        "<strong>Never use traces as the audit record.</strong> Traces are sampled; audit goes to an append-only "
        "sink.",
    ]

    css = (OUT_DIR / "overview.css").read_text(encoding="utf-8")
    p = []  # pages
    p.append(f"""
<section class="cover">
  <div class="kicker">Study plan · Runnable labs · Reference architecture</div>
  <h1 class="title">Google Agent Development Kit,<br>zero to hero</h1>
  <p class="subtitle">A 10-day learning plan and a working reference platform for building, governing and
  deploying multi-tenant AI agents on Google Cloud.</p>
  <div class="chips"><span>Technology leaders</span><span>Architects</span><span>Engineers getting started</span></div>
  {sk['cover'].svg()}
  <h2 class="inside">Inside</h2>
  {table(["Section", "Best for"], [
      ["The learning plan · Getting started", "Engineers starting the labs; leaders sizing the effort"],
      ["The running sample · Architecture · Who owns what", "Everyone: what gets built and why"],
      ["Inside a request · The adjudication workflow", "Engineers and architects"],
      ["Local and Google Cloud deployment · Delivery pipeline", "Architects, platform and DevOps engineers"],
      ["What ADK leaves to you · Recommendations", "Technology leadership"]], "compact")}
  <div class="facts">{esc(VERIFIED)} · Apache-2.0 · independent study guide, not affiliated with Google</div>
  <div class="disclaimer"><strong>Fictitious sample, public sources only.</strong> {DISCLAIMER}</div>
</section>""")

    p.append(f"""
<section>
  <h1>At a glance</h1>
  <div class="cols">
    <div class="panel">
      <h3>What this is</h3>
      <ul>
        <li>A <strong>10-day plan</strong> (2–3 hours a day) plus a 2-day capstone, for Google's Agent
        Development Kit (ADK) for Python, version 2.16.</li>
        <li><strong>Runnable labs</strong>: every day has a <code>start/</code> to work in and a
        <code>solution/</code>, with offline tests that need no cloud credentials.</li>
        <li>A <strong>full reference solution</strong>: a warranty-claim desk on a small multi-tenant agent
        platform, deployable to Cloud Run with one command.</li>
      </ul>
    </div>
    <div class="panel">
      <h3>Why it matters</h3>
      <p>Building one agent is easy. Running many of them, for many teams, with identity, audit, policy,
      evaluation and safe rollouts, is the hard part. The plan teaches ADK through that lens: every day ends with
      <em>platform implications</em>, the decisions an architect has to make.</p>
    </div>
  </div>
  <h2>What people leave with</h2>
  <div class="cols three">
    <div class="panel tint-blue"><h3>Leaders</h3><ul><li>A clear split between what use-case teams build and
    what the platform must own</li><li>A list of gaps ADK doesn't solve, with Google Cloud pairings</li>
    <li>A default hosting recommendation</li></ul></div>
    <div class="panel tint-green"><h3>Architects</h3><ul><li>A manifest-driven onboarding pattern</li>
    <li>Trust boundaries, tenant identity and audit design</li><li>An eval-gated canary pipeline</li></ul></div>
    <div class="panel tint-orange"><h3>Engineers</h3><ul><li>Hands-on ADK 2.x: agents, graph workflows, tools,
    MCP, A2A, state, plugins</li><li>Tracing and evaluation skills</li><li>A working codebase to copy from</li>
    </ul></div>
  </div>
  <h2>The one design principle</h2>
  <p class="lead">Keep two columns in mind every day. <strong>Column 1</strong> is what a use-case team writes.
  <strong>Column 2</strong> is what the platform injects. Each lesson's “platform implications” are about where the
  line between them falls (see <a href="#ownership">Who owns what</a>).</p>
  <h2>Commitment and cost</h2>
  {table(["", ""], [
      ["Time", "10 working days × 2–3 hours, plus a 2-day capstone (can be squeezed into 1)."],
      ["Prerequisites", "Python experience. One tool to install: <code>mise</code>; it installs Python 3.14, uv, "
       "Node, gcloud and Terraform."],
      ["Cloud spend", "None for days 1–10 offline tests. Trying agents live needs a Gemini API key or Vertex AI. "
       "The capstone creates billable Cloud Run, Cloud Build, storage and Agent Runtime resources; one task tears "
       "them all down."],
      ["Currency", "Verified against <code>google-adk</code> 2.16.1 on 2026-12-10. ADK changes quickly: the plan "
       "lists what changed recently and what couldn't be verified."]], "kv")}
</section>""")

    p.append(f"""
<section>
  <h1>The learning plan</h1>
  <p class="lead">Ten days build one running sample, layer by layer. The first half is about building and connecting
  agents; the second half is about governing, observing and shipping them as a platform.</p>
  {figure(sk['roadmap'], 'Ten lessons in six themes, then a capstone that puts them together.')}
  <p>Every day follows the same shape: <strong>objectives</strong>, <strong>reading</strong> (adk.dev, Google Cloud
  docs and ADK source), a <strong>lab</strong>, a short <strong>quiz</strong> with answers, and
  <strong>platform implications</strong>. Status markers flag what is in Preview, Deprecated or changed recently.</p>
</section>
<section>
  <h2>Day by day</h2>
  {table(["Day", "Topic", "What you build", "Platform takeaway"], days, "days")}
  <p class="small">ADK 2.0 replaced the old Sequential/Parallel/Loop agents with graph <code>Workflow</code>s,
  moved plugins onto <code>App</code>, and Vertex AI Agent Engine became <em>Agent Runtime</em>. Much published
  material predates this; the plan's “Read this first” section lists every change that matters.</p>
</section>""")

    p.append(f"""
<section>
  <h1>Getting started</h1>
  <p class="lead">One tool to install, four commands to a working lesson. Lesson tests use a scripted model, so
  they pass offline; credentials are only needed to talk to a real model.</p>
  <pre>mise run setup               # Python 3.14, uv, Node, gcloud, Terraform, deps, .env
mise run doctor              # check tools and model credentials
mise run test -- 1           # lesson 1's tests, offline
mise run web -- 1 --start    # work on lesson 1 in the ADK dev UI (needs a model: edit .env)</pre>
  {figure(sk['loop'], 'The daily loop. From lesson 3, <code>mise run services -- N</code> starts the supporting '
          'services (DMS, labor API, parts agent).')}
  <h2>Where things live</h2>
  {table(["Path", "What it holds"], [
      ["<code>adk-learning-plan/</code>", "The plan itself (markdown, also rendered as a web page)"],
      ["<code>labs/dayNN/start</code>, <code>labs/dayNN/solution</code>", "Your workspace for each lesson and its "
       "reference answer"],
      ["<code>solution/</code>", "The complete final system, runnable and deployable"],
      ["<code>docs/</code>", "Architecture for five roles, run-it-yourself scripts, evaluation, observability, "
       "configuration, deploy and tear-down"],
      ["<code>TIPS.md</code>", "ADK behaviours and gotchas found while building the labs, with how each was "
       "verified"],
      ["<code>source/</code>", "The annotated source the labs and solution are generated from (contributors only)"],
  ])}
  <h2>Model access</h2>
  <p>Either a <strong>Gemini API key</strong> (fastest to start) or <strong>Vertex AI</strong> on a Google Cloud
  project with Application Default Credentials. <code>SETUP.md</code> has the console steps, the
  <code>gcloud</code> commands and the <code>.env</code> values. Behind a corporate package mirror,
  <code>mise run setup</code> retries and the README explains how to keep <code>uv.lock</code> clean.</p>
</section>""")

    p.append(f"""
<section>
  <h1>The running sample: a warranty claim desk</h1>
  <p class="lead">A dealership service advisor files a warranty claim by chatting with an agent; an adjudication
  workflow approves it, denies it or hands it to a human adjuster. The domain is a familiar, generic industry
  process, chosen because it needs real systems, money limits, personal data and human sign-off: everything a
  platform has to govern. All data is fictitious.</p>
  <div class="cols">
    <div class="panel">
      <h3>An advisor files a claim</h3>
      <ol>
        <li>The advisor describes the repair: vehicle ID, mileage, symptom, fault code, part, cost.</li>
        <li>The desk looks up the vehicle, its service history, coverage, labor time, and part price and stock.</li>
        <li>It summarises (“covered under powertrain 5y/60k, part in stock in 2 days”) and asks to confirm.</li>
        <li>Over $1,000, the advisor must explicitly approve the submission.</li>
        <li>The claim is submitted, saved as a versioned file and recorded in the audit log.</li>
      </ol>
    </div>
    <div class="panel">
      <h3>The rules, in business terms</h3>
      {table(["Situation", "What happens"], [
          ["Outside the plan's years or miles", "Explained, never submitted"],
          ["Total over $1,000", "Advisor must approve"],
          ["Total over $5,000", "Blocked: needs an adjuster"],
          ["Malformed vehicle ID", "Rejected before any lookup"],
          ["E-mail or phone in chat", "Hidden from the model"],
          ["Every lookup and submission", "Audited: who, when, session"]], "compact")}
    </div>
  </div>
  <h2>Sample coverage plans (illustrative only)</h2>
  {table(["Plan", "Components", "Limit"], [
      ["Powertrain", "engine, transmission, drive axle", "5 years / 60,000 mi"],
      ["Basic", "infotainment, electrical, HVAC, suspension", "3 years / 36,000 mi"],
      ["Emissions", "catalytic converter, oxygen sensor", "8 years / 80,000 mi"]])}
  <p class="small">These plans, limits and thresholds are generic teaching values, not any manufacturer's terms.</p>
</section>""")

    p.append(f"""
<section>
  <h1>Architecture</h1>
  <p class="lead">Two agents a person talks to, four shared services they call, and a platform kit that wraps
  every use case with policy, audit, telemetry, identity and model routing.</p>
  {figure(sk['system'], 'Logical architecture. The desk calls shared services over three different protocols on '
          'purpose: MCP, OpenAPI and A2A are the three ways a platform exposes capabilities to agents.')}
  {table(["Component", "Built with", "Role"], [
      ["warranty_desk", "<code>LlmAgent</code> + sub-agents", "Conversational claim intake for the advisor"],
      ["claim_flow", "graph <code>Workflow</code>", "Deterministic adjudication; only the first step uses a "
       "model; pauses for a person"],
      ["DMS (mock)", "MCP server", "Vehicle, service history and coverage lookups"],
      ["Labor times", "REST + OpenAPI spec", "Standard repair times, turned into tools automatically"],
      ["parts_lookup", "ADK agent over A2A", "A shared agent other use cases could reuse"],
      ["platform_kit", "ADK plugins, OpenTelemetry", "What every use case gets without writing it"]], "compact")}
</section>""")

    p.append(f"""
<section id="ownership">
  <h1>Who owns what</h1>
  <p class="lead">The heart of the platform design. A use-case team ships a bundle (agent definitions, a manifest,
  eval cases). The platform validates it, injects everything mandatory and runs it.</p>
  {figure(sk['owner'], 'The two columns. The manifest names tools by catalog reference and models by class, never '
          'by URL or model name.')}
  <h2>Trust boundaries</h2>
  <ul>
    <li><strong>Every service has its own service account.</strong> The claim service may invoke exactly the three
    services it calls, plus Gemini. Nothing is public.</li>
    <li><strong>Tenant identity travels with every call</strong>: tenant, use-case and session headers on MCP and
    REST, and request metadata on A2A.</li>
    <li><strong>Prompts and tool payloads stay out of traces</strong> by default; the audit log stores a SHA-256
    digest of each tool result, not the result.</li>
    <li><strong>Sessions are scoped by app name</strong>, so the platform names each app
    <code>&lt;tenant&gt;__&lt;use case&gt;</code>.</li>
    <li><strong>Plugins run before the agent's own callbacks</strong> and can veto them, so a use case can't switch
    off audit or policy.</li>
  </ul>
</section>""")

    p.append(f"""
<section>
  <h1>Inside a request</h1>
  <p class="lead">Guardrails are layered by owner. When the model asks to submit a claim, platform plugins act first,
  then the use case's own checks, then the tool's confirmation step.</p>
  {figure(sk['guard'], 'Guardrail order for one tool call. A plugin that returns a result skips everything after '
          'it, which is how the ceiling blocks a $6,200 claim before the advisor is ever asked to confirm.')}
  <h2>The adjudication workflow</h2>
  {figure(sk['flow'], 'claim_flow as a graph workflow. Regulated decisions stay in deterministic code; the model '
          'only extracts the claim. A paused review survives restarts when sessions are durable.')}
  <p class="small">Fraud signals each add 0.4 to a risk score: an odometer reading well below the DMS record, an
  unknown vehicle, or no repair order on file.</p>
</section>""")

    p.append(f"""
<section>
  <h1>Local deployment</h1>
  <p class="lead">Everything runs as Python processes on the developer's machine. Two terminals: shared services in
  one, the ADK dev UI in the other.</p>
  {figure(sk['local'], 'Local topology. The dev UI starts its own DMS over stdio unless <code>DMS_MCP_URL</code> '
          'points at the shared one.')}
  <pre>mise run services -- final --with-claim   # terminal A: shared services + the manifest-built claim service
mise run web -- final --port 8080         # terminal B: dev UI; paste the scripted conversations
mise run traces -- --brief                # terminal C: the latest request as a span tree</pre>
  <p><code>docs/run-locally.md</code> has scripted conversations that pass and fail on purpose (an uncovered repair,
  a claim over the ceiling, a malformed vehicle ID), and what to look for in events, state, traces and the audit
  log.</p>
</section>""")

    p.append(f"""
<section>
  <h1>Google Cloud deployment</h1>
  <p class="lead">One container image runs in five roles. The pipeline deploys four of them as private Cloud Run
  services, each with its own service account; Gemini, sessions, artifacts and traces are managed services.</p>
  {figure(sk['cloud'], 'Google Cloud topology. Callers reach the private claim service with an ID token, for example '
          'through <code>gcloud run services proxy</code>.')}
  {table(["Concern", "How it is handled"], [
      ["Access", "All services <code>--no-allow-unauthenticated</code>; service-to-service calls carry ID tokens"],
      ["Sessions and memory", "Agent Runtime instance (<code>agentengine://</code> session URI)"],
      ["Artifacts and eval results", "Versioned Cloud Storage buckets"],
      ["Observability", "OpenTelemetry to Cloud Trace, Logging and Monitoring from every service"],
      ["Cost", "Every service scales to zero by default; <code>mise run deploy:destroy</code> removes everything"]],
      "compact")}
</section>""")

    p.append(f"""
<section>
  <h1>Delivery pipeline and evaluation</h1>
  <p class="lead">A change ships only if it passes evaluation on exactly the bundle being deployed, then earns
  traffic gradually. Production conversations feed new eval cases back in.</p>
  {figure(sk['pipe'], '<code>mise run deploy:all</code> runs the top row; the bottom row is the everyday '
          'development loop.')}
  {table(["Layer", "Needs a model", "Catches", "Misses"], [
      ["Offline tests", "No", "Wiring, plugin order, guardrails, workflow routing, pause and resume",
       "Anything about model behaviour"],
      ["Eval set", "Yes", "Wrong or missing tool calls, wrong order, unsupported answers",
       "Rare failures (raise the run count)"],
      ["Eval gate", "Yes", "The same, on the exact bundle being shipped", "Latency, real data"],
      ["Canary", "n/a", "Regressions under real traffic at 10%", "What nobody watches: read the traces"]],
      "compact")}
  <p class="small">Eval cases cover a two-turn happy path, an uncovered claim that must not be submitted, a parts
  lookup over A2A, a claim the ceiling blocks (the reply must not invent an escalation) and a simulated impatient
  advisor. Metrics: tool order, tool arguments, LLM-judged answers and yes/no rubrics.</p>
</section>""")

    p.append(f"""
<section>
  <h1>For leadership: what ADK leaves to you</h1>
  <p class="lead">ADK is a strong agent framework, not a platform. These concerns need platform investment; the plan
  pairs each with Google Cloud building blocks.</p>
  {table(["Concern", "Gap in ADK", "Pair with"], gaps, "compact")}
  <h2>Decisions this plan argues for</h2>
  <ol class="recs">{''.join(f'<li>{r}</li>' for r in recs)}</ol>
</section>""")

    p.append(f"""
<section>
  <h1>Next steps and notices</h1>
  <div class="cols">
    <div class="panel tint-blue"><h3>If you lead a team</h3><ul>
      <li>Read “At a glance”, “Who owns what” and “What ADK leaves to you”.</li>
      <li>Pick two engineers and an architect to do the plan together; review platform implications weekly.</li>
      <li>Use the capstone acceptance criteria as a definition of done for a first internal platform.</li>
    </ul></div>
    <div class="panel tint-green"><h3>If you are getting started</h3><ul>
      <li>Install mise, run <code>mise run setup</code>, then <code>mise run test -- 1</code>.</li>
      <li>Follow one day at a time; use <code>mise run diff</code> when stuck.</li>
      <li>Keep <code>TIPS.md</code> open: it records surprises found while building the labs.</li>
    </ul></div>
  </div>
  <h2>Sources</h2>
  <p>Google's public documentation at <a href="https://adk.dev">adk.dev</a> and docs.cloud.google.com; the
  open-source <a href="https://github.com/google/adk-python">google/adk-python</a> repository and its changelog;
  <a href="https://github.com/google/agents-cli">google/agents-cli</a>; and general, public descriptions of how
  vehicle warranty and dealer service processes work in the industry.</p>
  <h2 id="notices">Notices</h2>
  <div class="disclaimer big"><p><strong>Fictitious sample, public sources only.</strong> {DISCLAIMER}</p>
  <p>This is an independent study guide. It is not affiliated with, sponsored or endorsed by Google, or by any
  vehicle manufacturer, dealer or software vendor. Product names are trademarks of their owners and are used only
  to refer to those products. Code is licensed under Apache-2.0 and provided as is, without warranty. Diagram font:
  Kalam (SIL Open Font License 1.1).</p></div>
</section>""")

    doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{esc(TITLE)}</title>
<style>{css}</style></head>
<body>{''.join(p)}</body></html>"""
    return doc, warnings


def find_browser() -> str | None:
    if os.environ.get("CHROME"):
        return os.environ["CHROME"]
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome", "msedge"):
        if path := shutil.which(name):
            return path
    for path in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                 "/Applications/Chromium.app/Contents/MacOS/Chromium",
                 r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                 r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"):
        if Path(path).exists():
            return path
    return None


def print_pdf(browser: str) -> None:
    with tempfile.TemporaryDirectory() as profile:
        cmd = [browser, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={profile}",
               "--no-pdf-header-footer", "--virtual-time-budget=5000", f"--print-to-pdf={PDF_OUT}",
               HTML_OUT.as_uri()]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--html", action="store_true", help="write the HTML only")
    args = ap.parse_args()
    doc, warnings = build_html()
    HTML_OUT.write_text(doc, encoding="utf-8")
    print(f"wrote {HTML_OUT.relative_to(ROOT)}")
    for w in warnings:
        print(f"warning: {w}", file=sys.stderr)
    if args.html:
        return
    browser = find_browser()
    if not browser:
        raise SystemExit("No Chrome, Chromium or Edge found. Set CHROME=/path/to/browser, or use --html.")
    print_pdf(browser)
    print(f"wrote {PDF_OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
