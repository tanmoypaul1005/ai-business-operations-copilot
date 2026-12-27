# Architecture

```mermaid
flowchart LR
  B[Browser] --> W[Next.js web]
  W -- "/api/v1 proxy" --> A[FastAPI]
  A --> M[(MongoDB)]
  A --> R[(Redis, optional)]
  A --> Q[(Qdrant, optional)]
  A --> L[OpenAI / Gemini]
  A <--> X[External MCP servers]
```

| Path (under `apps/api/app`) | Responsibility |
|---|---|
| `api/` | HTTP routes |
| `core/` | settings, database, auth dependencies, encryption |
| `repositories/` | tenant-scoped queries (`organization_id` on every record) |
| `llm/` | provider abstraction |
| `rag/` | extraction, chunking, embeddings, hybrid retrieval, evaluation |
| `agents/` | LangGraph agents and workflows, tool registry |
| `mcp/` | MCP client and server |
| `tasks/` | background jobs (Celery, or inline with `TASKS_INLINE=true`) |

## Security

- Passwords are hashed with Argon2; sessions use httpOnly cookies, rotating refresh tokens and CSRF checks.
- Provider keys and MCP tokens are encrypted; only hashes of API tokens are stored.
- Tenant access is enforced in the backend, including vector search.
- Production blocks MCP URLs that point to private addresses.
- Guests cannot send invitations; guest creation is rate limited per IP.
