# Advanced feature audit

Based on reading the core backend modules, schemas, tests and main web pages. MCP internals, the time-travel
UI and deployment files were not re-reviewed.

## Reusable foundations
Tenant-scoped `Repo`, `registry` (providers, usage, cost, budget), `retrieve`, LangGraph agent graph with
approval interrupts and checkpoints, tool registry, background `enqueue`, SSE, rate limits, `Chart`.

| Feature | Exists | Missing | Database / API changes | Security | Tests needed |
|---|---|---|---|---|---|
| 1 Evaluation | See status file | Prompt version library, LLM-judge calibration | `evaluation_datasets`; extended `evaluations` | No side effects during runs | Metrics, isolation |
| 2 Workflow builder | Linear step workflows, validation, runs | Graph model, canvas, generation, simulation, versions | `workflow_versions`; generate/validate APIs | Only registered tools; approval | Generation, validation |
| 3 Security center | CSRF, RBAC, rate limits, untrusted-source prompt, SSRF block | Injection and PII detection, redaction, policies, events | `security_events`, `security_policies` | Redact secrets in logs | Detection, permissions |
| 4 Knowledge graph | Hybrid RAG, business collections | Extraction, resolution, graph UI | entity and relationship collections in MongoDB (`$graphLookup`) | Tenant filter on traversal | Retrieval, isolation |
| 5 Simulation | Order metrics | Forecasting, scenarios | `simulation_scenarios`, `simulation_runs` | Authorized data only | Calculations |
| 6 Documents | PDF, DOCX, TXT, MD, CSV text | OCR, images, XLSX, extraction, review, versions | `document_extractions` | File limits; no unverified inserts | Extraction |
| 7 Multi-agent | Single agents, traces, fork | Supervisor, handoffs, live graph | Parent/agent fields on execution steps | Per-agent tool limits | Events |
| 8 Router | Two providers, usage, budgets | Routing, fallback, health, alerts | `model_routing_policies`, `provider_health_records` | No fallback against policy | Fallback, budget |
