from fastapi import APIRouter
from fastapi.concurrency import run_in_threadpool

from app.eval.runner import evaluate_all

router = APIRouter(prefix="/api", tags=["eval"])


@router.get("/eval")
async def run_eval():
    return await run_in_threadpool(evaluate_all)
