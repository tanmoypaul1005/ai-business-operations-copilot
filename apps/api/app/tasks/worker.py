"""Celery worker. With TASKS_INLINE=true jobs run inside the API process instead (dev/tests)."""
import asyncio
import os

from celery import Celery

from app.core.config import get_settings
from app.core.db import close_db, connect_db
from app.rag import vector
from app.rag.evaluate import run_evaluation
from app.rag.pipeline import process_document

celery = Celery("copilot", broker=get_settings().redis_url)
celery.conf.update(task_acks_late=True, worker_prefetch_multiplier=1, task_time_limit=900,
                   broker_connection_retry_on_startup=True)

JOBS = {"process_document": process_document, "run_evaluation": run_evaluation}
_inline: set[asyncio.Task] = set()


async def _run(name: str, args: list[str]) -> None:
    await connect_db()
    try:
        await JOBS[name](*args)
    finally:
        await vector.close()
        await close_db()


@celery.task(name="run_job")
def run_job(name: str, args: list[str]) -> None:
    asyncio.run(_run(name, args))


async def enqueue(name: str, *args: str) -> None:
    if os.environ.get("VERCEL"):  # no worker, and work left after the response may be frozen
        await JOBS[name](*args)
    elif get_settings().tasks_inline:
        task = asyncio.create_task(JOBS[name](*args))
        _inline.add(task)
        task.add_done_callback(_inline.discard)
    else:
        await asyncio.to_thread(run_job.delay, name, list(args))
