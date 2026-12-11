# google-adk-learning-plan

A study plan and lab workspace for Google's **Agent Development Kit (ADK) for Python**. It is written for architects designing a multi-tenant agent hosting platform on Google Cloud.

**→ [The 10-day plan](adk-learning-plan/README.md)**

## What's here

| Path | Contents |
|---|---|
| [`adk-learning-plan/README.md`](adk-learning-plan/README.md) | The plan: 10 days plus a capstone. Each day has objectives, docs to read, a hands-on lab, a 5-question quiz with answers, and platform implications. It ends with a gap list of platform concerns ADK doesn't solve natively. |
| [`scripts/build_page.py`](scripts/build_page.py) | Renders the plan into a single self-contained HTML page: `uv run scripts/build_page.py` |
| [`site/index.html`](site/index.html) | The generated page. It is ready for GitHub Pages (deploy from branch, folder `/site`). |

Lab code for the running sample (`warranty/` with a mock DMS MCP server, a shared parts agent over A2A, and `platform_kit/`) is built up day by day as you work through the plan.

## The running sample

The labs build one **automotive warranty claim** use case:
- a mock Dealer Management System exposed as an **MCP** server;
- a shared **parts-lookup agent** exposed over **A2A**;
- **platform-owned** plugins for audit, policy and telemetry;
- a **manifest-driven** deployment to Cloud Run with tracing and an eval gate.

## Versions and currency

The plan was verified on **2026-12-10** against `google-adk` **2.16.1**, https://adk.dev and [google/adk-python](https://github.com/google/adk-python). ADK changes quickly: 2.0 replaced workflow agents with graph `Workflow`s, and Agent Engine was renamed Agent Runtime. Items marked Preview or Deprecated, and the "Things I couldn't fully verify" section, are the first to recheck.

All automotive names, VINs, part numbers and endpoints in the labs are fictitious sample data.

## License

[Apache-2.0](LICENSE)

This is an independent study guide. It is not affiliated with or endorsed by Google.
