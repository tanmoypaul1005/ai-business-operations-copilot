# Project status (2026-12-27)

## Done
- Backend API: auth with guest mode, organizations, chat (SSE), knowledge base and RAG, agents, workflows,
  MCP client and server, business data, dashboard, API tokens.
- Web: overview, chat (Markdown, code highlighting, model choice, stop, regenerate, rename, archive, search,
  feedback), knowledge base (search, folders, retry), agents, workflow editor, MCP, business data, analytics,
  settings, organization switcher, password reset, email verification and invitation pages.
- `apps/web/Dockerfile`, GitHub Actions workflow, README, architecture and deployment notes.

## Pending
- Drag-and-drop workflow canvas (React Flow); the editor is a step list.
- shadcn/ui, Zustand, TanStack Query, React Hook Form, Zod, Framer Motion; toasts, skeletons, theme toggle.
- RAG evaluation page, chunk viewer, document rename.
- Audit log page, webhooks, notifications, login history, avatar and timezone.
- Frontend component tests, Playwright tests, seed script.
- Remaining documents from the specification.

## Verification (2026-12-27)
- Web: TypeScript, lint and production build pass. No browser testing.
- API: imports and builds its OpenAPI schema. Tests not run since the guest and profile changes (no MongoDB available).
- Dockerfile and CI workflow have not been run.
