import csv
import io
import json

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from pydantic import ValidationError

from app.core.deps import Ctx, current_ctx, rate_limit
from app.llm import registry
from app.models import Agent, Evaluation, EvaluationDataset, KnowledgeBase
from app.schemas import DatasetIn, EvaluationIn
from app.tasks.worker import enqueue
from app.utils.common import out

router = APIRouter(tags=["evaluations"])
MAX_IMPORT_BYTES = 512 * 1024


def _manage(ctx: Ctx) -> None:
    ctx.require_account()
    ctx.require("documents.write")


@router.get("/evaluation-datasets")
async def list_datasets(ctx: Ctx = Depends(current_ctx)):
    return [out(d) for d in await ctx.repo(EvaluationDataset).find().sort("-created_at").limit(100).to_list()]


@router.post("/evaluation-datasets", status_code=201)
async def create_dataset(body: DatasetIn, ctx: Ctx = Depends(current_ctx)):
    _manage(ctx)
    return out(await ctx.repo(EvaluationDataset).add(**body.model_dump()))


def parse_cases(filename: str, data: bytes) -> list:
    """JSON: a list of cases, or {"cases": [...]}. CSV: a header row; list columns are separated by ';'."""
    text = data.decode("utf-8-sig")
    if filename.lower().endswith(".json"):
        loaded = json.loads(text)
        return loaded["cases"] if isinstance(loaded, dict) else loaded
    if not filename.lower().endswith(".csv"):
        raise ValueError("Use a .csv or .json file")
    rows = []
    for row in csv.DictReader(io.StringIO(text)):
        case = {"question": (row.get("question") or "").strip(), "expected": (row.get("expected") or "").strip()}
        for key in ("expected_sources", "expected_tools"):
            case[key] = [v.strip() for v in (row.get(key) or "").split(";") if v.strip()]
        rows.append(case)
    return rows


@router.post("/evaluation-datasets/import", status_code=201)
async def import_dataset(file: UploadFile, name: str = Form(min_length=1, max_length=120),
                         ctx: Ctx = Depends(current_ctx)):
    _manage(ctx)
    data = await file.read(MAX_IMPORT_BYTES + 1)
    if len(data) > MAX_IMPORT_BYTES:
        raise HTTPException(400, "The file is too large (512 KB at most)")
    try:
        body = DatasetIn(name=name, cases=parse_cases(file.filename or "", data))
    except ValidationError as e:
        error = e.errors()[0]
        raise HTTPException(400, f"{'.'.join(map(str, error['loc']))}: {error['msg']}")
    except (ValueError, KeyError, TypeError, csv.Error) as e:
        raise HTTPException(400, f"Could not read the file: {e}")
    return out(await ctx.repo(EvaluationDataset).add(**body.model_dump()))


@router.put("/evaluation-datasets/{dataset_id}")
async def update_dataset(dataset_id: str, body: DatasetIn, ctx: Ctx = Depends(current_ctx)):
    _manage(ctx)
    repo = ctx.repo(EvaluationDataset)
    return out(await repo.update(await repo.get(dataset_id), **body.model_dump()))


@router.delete("/evaluation-datasets/{dataset_id}")
async def delete_dataset(dataset_id: str, ctx: Ctx = Depends(current_ctx)):
    _manage(ctx)
    await ctx.repo(EvaluationDataset).delete(dataset_id)
    return {"ok": True}


@router.get("/evaluations")
async def list_evaluations(ctx: Ctx = Depends(current_ctx)):
    return [out(e) for e in await ctx.repo(Evaluation).find().sort("-created_at").limit(50).to_list()]


@router.get("/evaluations/{evaluation_id}")
async def get_evaluation(evaluation_id: str, ctx: Ctx = Depends(current_ctx)):
    return out(await ctx.repo(Evaluation).get(evaluation_id))


@router.post("/evaluations", status_code=201)
async def evaluate(body: EvaluationIn, ctx: Ctx = Depends(current_ctx)):
    _manage(ctx)
    await rate_limit(f"evaluate:{ctx.user_id}", 10)
    provider, model = body.provider, body.model
    if body.target == "agent":
        ctx.require("agents.run")
        agent = await ctx.repo(Agent).get(body.agent_id)
        target_name = agent.name
        model = model or ("" if provider else agent.model)
        provider = provider or agent.provider
    else:
        target_name = (await ctx.repo(KnowledgeBase).get(body.knowledge_base_id)).name
    provider, model = registry.resolve_model(ctx.org, provider, model)
    cases = [c.model_dump() for c in body.cases]
    if body.dataset_id:
        cases = (await ctx.repo(EvaluationDataset).get(body.dataset_id)).cases
    item = await ctx.repo(Evaluation).add(
        **body.model_dump(exclude={"cases", "provider", "model"}), cases=cases, target_name=target_name,
        provider=provider, model=model, judge_model=registry.resolve_model(ctx.org)[1])
    await enqueue("run_evaluation", ctx.org_id, str(item.id), ctx.user_id)
    return out(item)


@router.delete("/evaluations/{evaluation_id}")
async def delete_evaluation(evaluation_id: str, ctx: Ctx = Depends(current_ctx)):
    _manage(ctx)
    await ctx.repo(Evaluation).delete(evaluation_id)
    return {"ok": True}
