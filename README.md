# AI Business Operations Copilot

Multi-tenant AI workspace: chat with your business documents (RAG with citations), run LangGraph agents and
workflows with human approval, connect MCP servers, and manage products, orders and customers.
Core features can be tried without an account (guest workspace); MCP, workflows and settings need one.
Registering keeps the guest's data.

**Stack:** Next.js, FastAPI, MongoDB (Beanie), Redis, Qdrant (optional), OpenAI and Gemini.

## Run locally
<!-- .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000 -->
Needs Python 3.13, Node 24 and MongoDB (local or Atlas). Put settings in `.env` at the repository root
(see `.env.example`); at least one of `GEMINI_API_KEY` or `OPENAI_API_KEY` is needed for AI features.

```powershell
# terminal 1: API on port 8000
cd apps/api
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# terminal 2: web on port 3000
cd apps/web
npm install
npm run dev
```

Or with Docker: `docker compose up --build`.

## Test

```powershell
cd apps/api; .\.venv\Scripts\python.exe -m pytest    # needs MongoDB; Redis and Qdrant if configured
cd apps/web; npm run lint; npm run build
```

## Documentation

- [Architecture](docs/PROJECT_ARCHITECTURE.md)
- [Time-travel debugger](docs/TIME_TRAVEL.md)
- [Deployment](docs/DEPLOYMENT.md)
- [Project status](docs/PROJECT_STATUS.md)
- [AI evaluation](docs/AI_EVALUATION.md)
- [Advanced feature status](docs/ADVANCED_FEATURE_STATUS.md)
   