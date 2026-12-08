import logging

from fastapi import HTTPException
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from src.business.profile import PROFILE
from src.config.settings import Session, redis
from src.models.run import Run, conclusion_key
from src.schemas.resources import run_view
from src.services import datasets
from src.services.audit import record

WAKE_KEY = "workbench:wake"
logger = logging.getLogger(__name__)


def require(db, run_id):
    run = db.get(Run, run_id)
    if run is None:
        raise HTTPException(404, "计算单不存在。")
    return run


def list_runs():
    with Session() as db:
        return [run_view(run) for run in db.scalars(select(Run).order_by(Run.created_at.desc(), Run.id.desc()))]


def existing(db, dataset_id, parameter):
    return db.scalar(select(Run).where(Run.conclusion_key == conclusion_key(dataset_id, parameter)))


def submit(body, actor):
    control = PROFILE["parameter"]
    if not control["min"] <= body.parameter <= control["max"]:
        raise HTTPException(422, f"「{control['label']}」超出允许范围。")
    with Session.begin() as db:
        datasets.require(db, body.dataset_id)
        live = existing(db, body.dataset_id, body.parameter)
        if live is not None:
            # 同一批、同一参数已有结论或正在计算：重试直接返回原计算单，
            # 不新增第二条结论，也不改动已经发出的结果。
            response = run_view(live)
        else:
            run = Run(dataset_id=body.dataset_id, label=body.label, parameter=body.parameter, actor=actor,
                      conclusion_key=conclusion_key(body.dataset_id, body.parameter))
            try:
                with db.begin_nested():
                    db.add(run)
                    db.flush()
            except IntegrityError:
                # 并发提交撞上唯一索引：回读已存在的那条计算单。
                live = existing(db, body.dataset_id, body.parameter)
                if live is None:
                    raise
                response = run_view(live)
            else:
                record(db, actor, "run_queued", run.id)
                response = run_view(run)
    try:
        with redis.pipeline() as commands:
            commands.lpush(WAKE_KEY, response["id"])
            commands.ltrim(WAKE_KEY, 0, 99)
            commands.execute()
    except RedisError:
        logger.warning("Redis wake signal failed for %s. Worker will poll the database.", response["id"])
    return response
