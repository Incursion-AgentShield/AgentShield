from uuid import uuid4

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool

from app.agent.agent import resume_run, run_agent
from app.api.ws_manager import manager
from app.schemas.run import RunRequest
from app.storage import audit

router = APIRouter(prefix="/api/runs", tags=["runs"])


@router.post("")
async def create_run(req: RunRequest):
    result = await run_in_threadpool(run_agent, req.task, req.shield, req.inbox, provider=req.provider)
    result["run_id"] = uuid4().hex[:12]
    await run_in_threadpool(audit.save_run, result)
    for entry in result["log"]:
        await manager.broadcast({"run_id": result["run_id"], **entry})
    return result


@router.post("/{run_id}/approve")
async def approve_run(run_id: str, body: dict):
    decision = body.get("decision")
    call_key = body.get("call_key")
    if decision not in ("approve", "deny"):
        raise HTTPException(status_code=400, detail="decision must be 'approve' or 'deny'")
    run = audit.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    result = await run_in_threadpool(resume_run, run_id, decision, call_key)
    for entry in result.get("log", []):
        await manager.broadcast({"run_id": run_id, "resumed": True, **entry})
    return result


@router.get("")
def list_runs(limit: int = 50):
    return audit.list_runs(limit)


@router.get("/{run_id}")
def get_run(run_id: str):
    run = audit.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="run not found")
    return run
