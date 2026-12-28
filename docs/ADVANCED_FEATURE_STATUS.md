# Advanced feature status (2026-12-28)

## Completed
- Phase 1: audit and plan.

## Partially completed
- Feature 1, Evaluation Center: datasets with editor and CSV/JSON import, RAG and agent runs, metrics, progress,
  history chart, comparison with regressions, failed-case inspection. Missing: a named prompt version library
  (each run stores the prompt it tested), exportable reports, component and Playwright tests.

## Pending
Features 2-8.

## Tests executed
- API: 20 passed (17 existing, 3 new) against MongoDB, without Redis or Qdrant; the LLM is a test double.
- Web: TypeScript, ESLint and production build pass.
- Not run: browser testing of the new page, real-model evaluation, component tests, Playwright, Docker, CI,
  Python type checking.

## Known limitations
See AI_EVALUATION.md.

## Next
Workflow graph model and React Flow editor.
