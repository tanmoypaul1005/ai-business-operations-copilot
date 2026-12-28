import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api import agents, analytics, auth, business, chat, evaluations, knowledge, mcp, orgs
from app.core.config import get_settings
from app.core.db import close_db, connect_db, ping
from app.llm.base import LLMError
from app.mcp.server import create_app as create_mcp
from app.rag import vector

log = logging.getLogger("uvicorn.error")


def create_app() -> FastAPI:
    settings = get_settings()
    mcp_server, mcp_app = create_mcp()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await connect_db()
        async with mcp_server.session_manager.run():
            yield
        await vector.close()
        await close_db()

    app = FastAPI(title="AI Business Operations Copilot", lifespan=lifespan,
                  docs_url=None if settings.production else "/docs", redoc_url=None,
                  openapi_url=None if settings.production else "/openapi.json")

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.exception_handler(LLMError)
    async def llm_error(request: Request, exc: LLMError):
        return JSONResponse({"detail": str(exc)}, status_code=502)

    for module in (auth, orgs, chat, knowledge, agents, mcp, business, analytics, evaluations):
        app.include_router(module.router, prefix="/api/v1")

    @app.get("/health")
    async def health():
        try:
            await ping()
        except Exception:
            log.exception("Health check failed")
            return JSONResponse({"status": "unhealthy"}, status_code=503)
        return {"status": "ok"}

    app.mount("/", mcp_app)  # serves /mcp
    return app


app = create_app()
