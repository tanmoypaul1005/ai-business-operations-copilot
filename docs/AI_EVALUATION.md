# AI evaluation

```mermaid
flowchart LR
  D[Dataset] --> R[Run: config snapshot] --> J[Background job] --> T{Target}
  T -- RAG --> P[retrieve + answer]
  T -- Agent --> G[agent graph, writes simulated]
  P & G --> M[exact metrics + LLM judge] --> S[(evaluations)]
```

## API (under `/api/v1`, account and `documents.write` needed for changes)
- `GET|POST /evaluation-datasets`, `PUT|DELETE /evaluation-datasets/{id}`
- `POST /evaluation-datasets/import` (multipart `file`, `name`)
- `GET|POST /evaluations`, `GET|DELETE /evaluations/{id}`

```json
{"name": "baseline", "target": "rag", "knowledge_base_id": "...", "dataset_id": "...",
 "provider": "gemini", "model": "gemini-3.8-flash", "system_prompt": ""}
```

CSV columns: `question,expected,expected_sources,expected_tools` (lists separated by `;`).

## Metrics
- Exact: source recall, citation validity (cited numbers exist; not whether the claim is supported), tool
  accuracy (Jaccard of tool sets), task completion, latency, tokens, estimated cost.
- Judge (the organization's default model): context precision and recall, retrieval relevance, faithfulness,
  answer relevance, correctness. These are model opinions, not ground truth.
- A case passes when the mean of its applicable quality metrics is at least 0.7. Faithfulness below 0.5 is
  flagged as a possible hallucination.

## Limitations
- 25 cases per run; cases run one after another.
- Cost excludes judge and embedding calls (they are still counted in organization usage).
- Agent runs simulate write and MCP tools, so results of those actions are not tested.
- If the process stops during a run it stays "running"; delete it and start again. On Vercel the request
  waits for the whole run and may time out.
