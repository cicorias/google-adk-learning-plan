# /// script
# requires-python = ">=3.11"
# dependencies = ["markdown-it-py[plugins]==3.0.0", "mdit-py-plugins==0.4.2"]
# ///
"""Render adk-learning-plan/README.md into a single self-contained HTML page.

Usage:  uv run scripts/build_page.py            -> site/index.html
The markdown is the source of truth; the page is a generated view of it
(suitable for GitHub Pages: Settings → Pages → Deploy from branch → /site).
"""
from __future__ import annotations

import html
import re
from pathlib import Path

from markdown_it import MarkdownIt
from mdit_py_plugins.anchors import anchors_plugin

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "adk-learning-plan" / "README.md"
OUT = ROOT / "site" / "index.html"

# Status markers in the markdown -> small coloured dots with a tooltip (no emoji in the page).
MARKERS = {
    "🟡": ("pv", "Preview / experimental"),
    "🔴": ("dp", "Deprecated"),
    "🆕": ("nw", "Changed recently"),
    "✅": ("ok", "Executed against ADK 2.16.1"),
    "⚠️": ("wn", "Watch out"),
}

# The timetable shown at the top: (day, topic, what the lab adds to the running sample)
DAYS = [
    ("1", "LlmAgent and multi-agent trees", "Intake tree, App, agent modes"),
    ("2", "Workflows", "Claim triage as a graph Workflow"),
    ("3", "Tools", "Mock DMS over MCP, OpenAPI, confirmation"),
    ("4", "A2A", "Shared parts-lookup agent, exposed and consumed"),
    ("5", "Sessions, state, memory, artifacts", "Durable claims, RO uploads, recall"),
    ("6", "Callbacks and plugins", "Platform audit and policy plugins"),
    ("7", "Auth", "Dealer-delegated OAuth, Entra, agent identity"),
    ("8", "OpenTelemetry", "One trace across MCP and A2A hops"),
    ("9", "Evaluation and safety", "Eval gate, Model Armor, sandboxes"),
    ("10", "Config, model routing, deploy targets", "YAML agents, Claude, runtime choice"),
    ("11–12", "Capstone", "Manifest → Cloud Run, traced, audited, gated"),
]


def render_markdown(text: str) -> tuple[str, list[tuple[str, str]]]:
    md = MarkdownIt("commonmark", {"html": True, "typographer": False}).enable("table")
    md.use(anchors_plugin, min_level=2, max_level=2, permalink=False)
    tokens = md.parse(text)
    toc = []
    for i, t in enumerate(tokens):
        if t.type == "heading_open" and t.tag == "h2":
            toc.append((t.attrs.get("id", ""), tokens[i + 1].content))
    body = md.renderer.render(tokens, md.options, {})
    # Wrap tables and code blocks for horizontal scrolling; add copy buttons.
    body = body.replace("<table>", '<div class="scroll"><table>').replace("</table>", "</table></div>")
    body = re.sub(r"<pre><code([^>]*)>", r'<div class="code"><button class="cp" type="button">Copy</button><pre><code\1>', body)
    body = body.replace("</code></pre>", "</code></pre></div>")
    for mark, (cls, label) in MARKERS.items():
        body = body.replace(mark, f'<span class="mk {cls}" title="{label}" aria-label="{label}"></span>')
    body = body.replace("️", "")
    return body, toc


def short_label(title: str) -> str:
    m = re.match(r"(Day \d+|Capstone|Gap list|Lab environment|Things I couldn|0\. Read this first)", title)
    if not m:
        return title
    return {"0. Read this first": "What changed", "Things I couldn": "Unverified",
            "Lab environment": "Setup", "Gap list": "Gap list"}.get(m.group(1), m.group(1))


def build() -> str:
    text = SRC.read_text(encoding="utf-8")
    # Drop the H1 + intro paragraph block; the page header carries them.
    head, _, rest = text.partition("\n---\n")
    body, toc = render_markdown(rest)
    intro_html, _ = render_markdown(head.split("\n", 1)[1])
    nav = "".join(f'<a href="#{html.escape(i)}">{html.escape(short_label(t))}</a>' for i, t in toc)
    rows = "".join(
        f'<li><span class="dn">{d}</span><span class="dt">{html.escape(t)}</span>'
        f'<span class="dl">{html.escape(label)}</span></li>'
        for d, t, label in DAYS
    )
    return TEMPLATE.format(intro=intro_html, nav=nav, rows=rows, body=body)


TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ADK zero-to-hero plan</title>
<meta name="claude:search" content="A ten-day study plan for Google's Agent Development Kit for Python, laid out like a railway timetable with large day numbers. Each day has objectives, reading links, a hands-on lab on one running warranty-claim sample, a quiz with answers, and platform implications for multi-tenant hosting. Ends with a manifest-driven Cloud Run capstone and a gap list. Also a curriculum, syllabus or course outline.">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,400..800&family=JetBrains+Mono:wght@400;600&display=swap" rel="stylesheet">
<style>
/* VOICE work: a reference document an architect returns to daily
   IDEA a Swiss railway timetable: each day is a departure, the capstone the terminus
   PICTURE the timetable board itself: huge hanging day numerals, topic, what the lab adds
   COLOUR white / near-black, signal red for the route and markers, one grey; night #0e0e0e
   TYPE Archivo expanded 800 for display, Archivo text, JetBrains Mono for code
   LAYOUT title across the top with thick rule, board full width beneath; then one reading column with wide tables */
:root{{color-scheme:light dark;--bg:light-dark(#fff,#0e0e0e);--ink:light-dark(#111,#ededed);--red:light-dark(#e4002b,#ff3355);--grey:light-dark(#6b6b6b,#9a9a9a);--rule:light-dark(#e3e3e3,#2a2a2a);--soft:light-dark(#f5f5f5,#171717);--amber:light-dark(#c98a00,#e0a82e);--green:light-dark(#178a3e,#3fbf6a);--blue:light-dark(#1f5fd1,#5b8ff0)}}
:root[data-theme=light]{{color-scheme:light}}
:root[data-theme=dark]{{color-scheme:dark}}
*{{box-sizing:border-box;min-width:0}}
html{{scroll-padding-top:72px}}
body{{margin:0;background:var(--bg);color:var(--ink);font:16.5px/1.6 Archivo,system-ui,-apple-system,sans-serif;font-stretch:100%;overflow-x:clip}}
.band{{padding:clamp(28px,4vw,56px) max(5vw,16px)}}
.wrap{{max-width:1240px;margin:0 auto}}
header{{border-top:10px solid var(--ink)}}
h1{{font-stretch:112%;font-weight:800;font-size:clamp(34px,5.4vw,56px);line-height:1.04;letter-spacing:-.02em;margin:0 0 14px;text-wrap:balance;max-width:20ch}}
.lede{{max-width:72ch;color:var(--ink)}}
.lede p{{margin:.4em 0}}
.lede ul{{margin:.3em 0;padding-left:1.2em}}
.board{{list-style:none;margin:26px 0 0;padding:0;border-top:3px solid var(--ink)}}
.board li{{display:grid;grid-template-columns:minmax(4.2ch,7.5rem) minmax(0,1.1fr) minmax(0,1fr);gap:0 24px;align-items:baseline;padding:10px 0;border-bottom:1px solid var(--rule)}}
.board li:last-child{{border-bottom:3px solid var(--ink)}}
.dn{{font-stretch:112%;font-weight:800;font-size:clamp(30px,4.2vw,48px);line-height:1;letter-spacing:-.03em;font-variant-numeric:tabular-nums;white-space:nowrap}}
.board li:last-child .dn{{color:var(--red)}}
.dt{{font-weight:700;font-size:18px;line-height:1.25}}
.dl{{color:var(--grey);font-size:15.5px;line-height:1.35}}
nav.toc{{position:relative;z-index:5;background:var(--bg);border-bottom:1px solid var(--rule)}}
.toc .row{{display:flex;gap:4px 18px;overflow-x:auto;padding:10px max(5vw,16px);max-width:1240px;margin:0 auto;scrollbar-width:thin}}
.toc a{{flex:none;color:var(--ink);text-decoration:none;font-weight:600;font-size:14.5px;padding:8px 0;border-bottom:2px solid transparent}}
.toc a:hover,.toc a:focus-visible{{border-color:var(--red);outline:none}}
@media(min-width:900px){{nav.toc{{position:sticky;top:0}}}}
main{{max-width:880px;margin:0 auto}}
main h2{{font-stretch:112%;font-weight:800;font-size:clamp(26px,3.4vw,36px);line-height:1.08;letter-spacing:-.02em;margin:2.4em 0 .5em;padding-top:14px;border-top:6px solid var(--ink);text-wrap:balance}}
main h2:first-child{{margin-top:0}}
main h3{{font-size:20px;line-height:1.25;margin:1.8em 0 .4em}}
main p,main li{{max-width:72ch}}
main ul,main ol{{padding-left:1.3em}}
main li{{margin:.25em 0}}
main li>ul,main li>ol{{margin:.2em 0}}
strong{{font-weight:700}}
a{{color:var(--blue);text-underline-offset:2px}}
code{{font:0.88em/1.4 "JetBrains Mono",ui-monospace,monospace;background:var(--soft);padding:.08em .32em;border-radius:3px;overflow-wrap:anywhere}}
.code{{position:relative;margin:1em 0}}
pre{{overflow-x:auto;background:var(--soft);border-left:3px solid var(--red);padding:14px 16px;margin:0;line-height:1.5}}
pre code{{background:none;padding:0;font-size:13.5px;overflow-wrap:normal;white-space:pre}}
.cp{{position:absolute;top:6px;right:6px;font:600 13px Archivo,sans-serif;min-height:32px;padding:4px 12px;background:var(--bg);color:var(--ink);border:1px solid var(--rule);border-radius:3px;cursor:pointer}}
.cp:hover,.cp:focus-visible{{border-color:var(--red);outline:none}}
.scroll{{overflow-x:auto;margin:1em 0}}
table{{border-collapse:collapse;width:100%;font-size:14.5px;line-height:1.45}}
th{{text-align:left;font-weight:700;border-bottom:2px solid var(--ink);padding:8px 10px 6px;vertical-align:bottom}}
td{{border-bottom:1px solid var(--rule);padding:8px 10px;vertical-align:top}}
td:first-child{{font-weight:600}}
main>.scroll table{{min-width:640px}}
details{{margin:1.2em 0;border:1px solid var(--rule);border-radius:4px;padding:0 14px}}
summary{{cursor:pointer;font-weight:700;padding:10px 0;min-height:44px;display:flex;align-items:center}}
details[open]{{padding-bottom:10px}}
main>hr{{display:none}}
.mk{{display:inline-block;width:.62em;height:.62em;border-radius:50%;vertical-align:.06em;margin:0 .18em}}
.mk.pv{{background:var(--amber)}}
.mk.dp{{background:var(--red)}}
.mk.nw{{background:var(--blue)}}
.mk.ok{{background:var(--green)}}
.mk.wn{{background:transparent;border:2px solid var(--red)}}
.legend{{display:flex;flex-wrap:wrap;gap:6px 18px;font-size:14px;color:var(--grey);margin-top:14px}}
footer{{border-top:3px solid var(--ink);color:var(--grey);font-size:14px}}
@media(max-width:600px){{
.board li{{grid-template-columns:3.6rem minmax(0,1fr);gap:2px 12px}}
.dn{{grid-row:span 2;font-size:30px}}
.dl{{grid-column:2}}
table{{font-size:13px}}
th,td{{padding:6px 5px}}
}}
@media(prefers-reduced-motion:no-preference){{.toc a{{transition:border-color .15s}}}}
</style>
</head>
<body>
<header class="band"><div class="wrap">
<h1>ADK zero-to-hero: a 10-day plan for platform architects</h1>
<div class="lede">{intro}</div>
<ol class="board" aria-label="Schedule">{rows}</ol>
</div></header>
<nav class="toc" aria-label="Sections"><div class="row">{nav}</div></nav>
<div class="band"><main>
{body}
</main></div>
<footer class="band"><div class="wrap">Generated from <code>adk-learning-plan/README.md</code> by <code>scripts/build_page.py</code>. The markdown in the repository is the source of truth.</div></footer>
<script>
{{
  for (const b of document.querySelectorAll('.cp')) {{
    b.addEventListener('click', async () => {{
      const code = b.parentElement.querySelector('code');
      try {{ await navigator.clipboard.writeText(code.textContent); b.textContent = 'Copied'; }}
      catch (e) {{ b.textContent = 'Select and copy'; }}
      setTimeout(() => {{ b.textContent = 'Copy'; }}, 1600);
    }});
  }}
}}
</script>
</body>
</html>
"""

if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(build(), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} ({OUT.stat().st_size // 1024} KiB)")
