# Project status (2026-12-27)

## Done
- Backend API: auth with guest mode, organizations, chat (SSE), knowledge base and RAG, agents, workflows,
  MCP client and server, business data, dashboard, API tokens.
- Web: overview, chat (Markdown, code highlighting, model choice, stop, regenerate, rename, archive, search,
  feedback), knowledge base (search, folders, retry), agents, workflow editor, MCP, business data, analytics,
  settings, organization switcher, password reset, email verification and invitation pages.
- `apps/web/Dockerfile`, GitHub Actions workflow, README, architecture and deployment notes.

- AI limits: organization monthly token quota and budget, guest daily token limit. Roadmap: IMPLEMENTATION_PLAN.md.

- Agent Time-Travel Debugger (`/traces`): step timeline, fork, compare. See TIME_TRAVEL.md.

- Guests: MCP, workflows, settings, API tokens, agent editing and organizations need an account; 3 documents max.

## Pending
- Drag-and-drop workflow canvas (React Flow); the editor is a step list.
- shadcn/ui, Zustand, TanStack Query, React Hook Form, Zod, Framer Motion; toasts, skeletons, theme toggle.
- RAG evaluation page, chunk viewer, document rename.
- Audit log page, webhooks, notifications, login history, avatar and timezone.
- Frontend component tests, Playwright tests, seed script.
- Remaining documents from the specification.

## Verification (2026-12-27)
- Web: TypeScript, lint and production build pass. No browser testing.
- API: 17 end-to-end tests pass (MongoDB Atlas, no Redis or Qdrant), including guest mode and AI limits.
- Dockerfile and CI workflow have not been run.
