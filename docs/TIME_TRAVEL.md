# Agent Time-Travel Debugger

Inspect every model and tool call of an agent run, fork from any model call with different instructions or
model, and compare both runs. Page: `/traces`.

```mermaid
flowchart LR
  R[Original run] --> S1[Model call 1] --> T[Tool call] --> S2[Model call 2]
  S2 -. "checkpoint before call 2" .-> F[Fork: new instructions or model] --> S3[Model call 2 again]
```

- LangGraph saves a checkpoint in MongoDB after each node. A fork reads the messages from the checkpoint
  just before the chosen model call and starts a new run from them. The original is not changed.
- Tool results before the fork point are reused, not executed again.
- After the fork point, `update_order_status` asks for approval as usual, and **every** MCP tool needs
  approval in a fork, even if its connection does not require it.
- Forks count against the same AI limits and rate limits, and are not used as agent memory.
- Covers agent runs only, not workflow runs. Runs made before this feature cannot be forked.

## Measured (2026-12-27, one run of the demo task, gemini-3.5-flash-lite)

| | Tokens | Estimated cost | Duration |
|---|---|---|---|
| Full run (3 model calls) | 1,817 | $0.000842 | 6.4 s |
| Fork from the last model call | 714 | $0.000296 | 4.8 s |

A single sample, and the fork asked for a shorter answer: illustrative, not a benchmark.
