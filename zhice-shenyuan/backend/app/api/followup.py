"""专家模式任务追问路由。

在已完成任务上追加新的检索与问答，
支持依据当前研究（研究问题/假设/证据链）进行连续追问。
"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.db import get_db
from app.models.tables import Task, TaskFollowup
from app.schemas.quick import FollowupIn, FollowupOut
from app.services.quick_qa_service import get_quick_qa_service

router = APIRouter()


@router.post("/{task_id}/followup", response_model=FollowupOut)
async def submit_followup(
    task_id: str,
    payload: FollowupIn,
    db: Session = Depends(get_db),
):
    """在任务上提交追问，基于研究背景 + RAG 检索 + 追问历史生成回答。"""
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")

    service = get_quick_qa_service()
    result = await service.task_followup(task_id, payload.question)

    # 返回刚保存的追问记录
    record = db.get(TaskFollowup, result["followup_id"])
    if record is None:
        raise HTTPException(status_code=500, detail="追问记录保存失败")
    return record


@router.get("/{task_id}/followups", response_model=list[FollowupOut])
async def list_followups(task_id: str, db: Session = Depends(get_db)):
    """查询任务的追问历史（按时间升序）。"""
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    stmt = (
        select(TaskFollowup)
        .where(TaskFollowup.task_id == task_id)
        .order_by(TaskFollowup.created_at.asc(), TaskFollowup.id.asc())
    )
    return db.execute(stmt).scalars().all()
