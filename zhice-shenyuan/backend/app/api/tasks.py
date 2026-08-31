"""任务路由。"""

import threading
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.db import get_db, next_task_code
from app.models.tables import AgentRun, Task, TaskStatus
from app.schemas.task import TaskCreateIn, TaskOut, AgentRunOut
from app.services.task_runner import run_task_in_background

router = APIRouter()


@router.post("", response_model=TaskOut)
async def create_task(
    payload: TaskCreateIn,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """创建并启动 AI Scientist 分析任务。"""
    task = Task(
        project_id=payload.project_id,
        title=payload.title,
        research_question=payload.research_question,
        direction=payload.direction,
        status=TaskStatus.PENDING.value,
        task_code=next_task_code(db),
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # 在后台线程中启动任务执行器（独立 event loop）
    thread = threading.Thread(
        target=run_task_in_background,
        args=(task.id,),
        daemon=True,
    )
    thread.start()

    return task


@router.get("", response_model=list[TaskOut])
async def list_tasks(
    project_id: str | None = None,
    status: str | None = None,
    limit: int | None = None,
    db: Session = Depends(get_db),
):
    """查询任务列表。

    Args:
        project_id: 按项目过滤
        status: 按状态过滤
        limit: 限制返回数量（按创建时间倒序后截取）
    """
    stmt = select(Task)
    if project_id:
        stmt = stmt.where(Task.project_id == project_id)
    if status:
        stmt = stmt.where(Task.status == status)
    stmt = stmt.order_by(Task.created_at.desc())
    if limit:
        stmt = stmt.limit(limit)
    return db.execute(stmt).scalars().all()


@router.get("/{task_id}", response_model=TaskOut)
async def get_task(task_id: str, db: Session = Depends(get_db)):
    """查询任务状态。"""
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    return task


@router.get("/{task_id}/agents", response_model=list[AgentRunOut])
async def list_agent_runs(task_id: str, db: Session = Depends(get_db)):
    """查询任务的 Agent 执行记录。"""
    stmt = (
        select(AgentRun)
        .where(AgentRun.task_id == task_id)
        .order_by(AgentRun.created_at.asc())
    )
    return db.execute(stmt).scalars().all()


@router.post("/{task_id}/cancel")
async def cancel_task(task_id: str, db: Session = Depends(get_db)):
    """取消任务。

    同时设置取消标志，后台线程中的 Agent 在下次检查时退出。
    通过事件总线推送 task_end 事件，让 SSE 客户端立即收到取消通知。
    """
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    if task.status in (
        TaskStatus.SUCCESS.value,
        TaskStatus.FAILED.value,
        TaskStatus.CANCELLED.value,
    ):
        raise HTTPException(status_code=400, detail="任务已结束，无法取消")

    # 设置取消标志，通知后台线程停止
    from app.services.task_runner import cancel_task_flag
    from app.services.event_bus import TaskEvent, emit_event

    cancel_task_flag(task_id)

    task.status = TaskStatus.CANCELLED.value
    task.finished_at = datetime.now(timezone.utc)
    db.add(task)
    db.commit()

    # 推送 task_end 事件，让 SSE 客户端立即响应（无需等待后台线程检测标志）
    await emit_event(
        TaskEvent(
            event="task_end",
            task_id=task_id,
            status=TaskStatus.CANCELLED.value,
            message="任务已取消",
        )
    )

    return {"detail": "任务已取消", "task_id": task_id, "status": task.status}


@router.delete("/{task_id}")
async def delete_task(task_id: str, db: Session = Depends(get_db)):
    """删除任务及其关联数据（Agent 记录、假设、证据、报告等）。"""
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")

    # 级联删除关联数据
    from app.models.tables import AgentRun, Evidence, FeedbackRecord, Hypothesis, Report

    db.query(AgentRun).filter(AgentRun.task_id == task_id).delete()
    db.query(Evidence).filter(Evidence.task_id == task_id).delete()
    db.query(Hypothesis).filter(Hypothesis.task_id == task_id).delete()
    db.query(Report).filter(Report.task_id == task_id).delete()
    db.query(FeedbackRecord).filter(FeedbackRecord.task_id == task_id).delete()
    db.delete(task)
    db.commit()
    return {"detail": "任务已删除", "task_id": task_id}
