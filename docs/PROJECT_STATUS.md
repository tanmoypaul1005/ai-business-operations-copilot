# Project status (2026-12-26)

## Done
- Backend API: auth, organizations, members, chat (SSE), knowledge base and RAG, agents (LangGraph),
  workflows, MCP client and server, products, customers, orders, dashboard, API tokens.
- Frontend: sign in and register, overview, chat, knowledge base, agents (run and approval),
  products, customers, orders.
- Storage: local, S3 or Cloudinary. Vectors: Qdrant or MongoDB. Rate limits: Redis or MongoDB.
- Vercel configuration (`vercel.json`). Not yet deployed.

## Pending
Frontend pages (backend exists):
- MCP integrations, workflow builder, analytics page, settings (organization, members, AI, API tokens, sessions)
- Email verification, password reset and invitation pages
- Organization switcher, document folders/search, chat model selection, stop/regenerate, Markdown rendering

Spec items not built:
- shadcn/ui, Zustand, TanStack Query, React Hook Form, Zod, Recharts, Framer Motion, React Flow
- Frontend component tests, Playwright tests, GitHub Actions
- `apps/web/Dockerfile` (referenced by `docker-compose.yml`)
- Documents in section 23 of the specification
- Seed scripts

Not audited against the specification: audit logs, webhooks, document rename, chunk viewer,
login history, avatar and timezone settings.

## Tests
- Backend: 11 end-to-end tests passed in two runs (run together they exceed the registration rate limit).
- Frontend: TypeScript check and production build only; no browser testing.
