from fastapi import APIRouter, HTTPException

from src.config.settings import Session
from src.constants.workflow import Stage
from src.services.runs import require

from .allocation import roll_manifest

router = APIRouter(prefix="/domain", tags=["卷纸备料"])


@router.get("/roll-allocation/{run_id}")
def roll_allocation(run_id: str):
    with Session() as db:
        run = require(db, run_id)
        if run.status != Stage.SUCCEEDED.value:
            raise HTTPException(409, "备料估算完成后才能生成卷芯分配单。")
        return {"run_id": run_id, "release": run.result.get("release"), **roll_manifest(run.result["rows"])}


@router.get("/batch-release/{run_id}")
def batch_release(run_id: str):
    with Session() as db:
        run = require(db, run_id)
        if run.status != Stage.SUCCEEDED.value:
            raise HTTPException(409, "备料估算完成后才能判定批次能否放行。")
        if not run.result.get("release"):
            raise HTTPException(409, "这次计算没有放行结论，请创建新的计算单。")
        return {"run_id": run_id, **run.result["release"]}
