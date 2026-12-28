# Advanced implementation plan

MongoDB only; no new infrastructure. Each step ships backend, UI, tests and status update.

1. Audit and plan. Done.
2. Evaluation Center (includes RAG evaluation). Done, see status.
3. Workflow graph model (branching, delay, approval) with a React Flow editor; keep step lists working.
4. Natural-language workflow generation on that graph, with validation, preview and approval.
5. Security pipeline around ingestion, retrieval and tool execution.
6. Document intelligence (OCR, extraction, human review).
7. Knowledge graph.
8. Supervisor agent and live execution view on `/traces`.
9. Model router and fallback.
10. Business simulation.
11. Playwright and component tests, Docker and CI verification.
