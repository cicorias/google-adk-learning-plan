# Labs

Each lesson has a `start/` (work here) and a `solution/` (the reference answer). Everything in this folder is
generated from the annotated [`../source/`](../source/) by `mise run labs:generate`, together with
[`../solution/`](../solution/), the full final solution.

| Lesson | Topic | TODOs |
|---|---|---|
| [Day 1](day01/README.md) | LlmAgent and multi-agent trees | 1 |
| [Day 2](day02/README.md) | Workflows | 4 |
| [Day 3](day03/README.md) | Tools: function, OpenAPI, MCP, agent-as-tool | 7 |
| [Day 4](day04/README.md) | A2A: exposing and consuming agents | 5 |
| [Day 5](day05/README.md) | Sessions, state, memory and artifacts | 7 |
| [Day 6](day06/README.md) | Callbacks and plugins | 7 |
| [Day 7](day07/README.md) | Auth | 6 |
| [Day 8](day08/README.md) | OpenTelemetry | 6 |
| [Day 9](day09/README.md) | Evaluation, safety and code-execution sandboxing | 4 |
| [Day 10](day10/README.md) | Config-driven agents, model routing, deployment targets | 8 |
| [Capstone](capstone/README.md) | Capstone: manifest-driven deploy to Cloud Run | 5 |

The running sample is an automotive warranty claim desk: a mock dealer management system (DMS) over MCP, a
shared parts-lookup agent over A2A, and platform-owned plugins for policy, audit and telemetry. All names, VINs,
part numbers and endpoints are fictitious.
