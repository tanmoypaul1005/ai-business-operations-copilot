# Implementation plan

The extended specification is built on the existing application, not from scratch.

| Area | State | Milestone |
|---|---|---|
| Auth, multi-tenancy, streaming chat, business data, MCP | Built | |
| Cost and budget governance | Token quota, monthly budget, guest limit | 1 (done); per-agent budgets, alerts later |
| Approval center (list, reasons, expiry, history) | Approval exists inside agent runs only | 2 |
| Observability (traces, latency, replay) | Usage and execution records only | 3 |
| Evaluation lab (UI, model and prompt comparison) | Backend evaluation only | 4 |
| Advanced RAG (rewriting, parent-child, OCR, versions, citation checks) | Hybrid search, LLM rerank, citations | 5 |
| Multi-agent supervisor and execution graph | Single agents and linear workflows | 6 |
| Workflow canvas, simulation, versions | Step list editor | 7 |
| Document intelligence, forecasting, knowledge graph | Not built | 8 |
| LLM router with fallback | Provider abstraction only | 9 |
| Demo data, Playwright, remaining documents | Not built | 10 |
