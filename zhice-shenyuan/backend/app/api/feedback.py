"""人在回路反馈路由。"""

import asyncio
import threading
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.db import get_db
from app.models.tables import FeedbackRecord, FeedbackType, Task, TaskStatus
from app.schemas.feedback import FeedbackIn, FeedbackOut

router = APIRouter()


def _run_feedback_in_background(
    task_id: str,
    feedback_type: str,
    user_comment: str | None,
) -> None:
    """在后台线程中执行反馈迭代。"""
    try:
        from app.agents.graph import run_feedback

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(
                run_feedback(task_id, feedback_type, user_comment)
            )
        finally:
            loop.close()
    except Exception as e:
        from loguru import logger
        logger.exception(f"反馈迭代后台任务异常: {e}")


@router.post("/{task_id}/feedback", response_model=FeedbackOut)
async def submit_feedback(
    task_id: str,
    payload: FeedbackIn,
    db: Session = Depends(get_db),
):
    """提交用户反馈并触发增量假设迭代。

    反馈类型：
    - 更偏地质机制：强化地质机制分析
    - 更偏工程验证：强化工程验证方案
    - 提高创新性：引入跨学科方法
    - 补充参考文献：从证据中提取更多引用
    - 重新设计实验：重新设计 Baselines 和 Metrics

    与 MVP 阶段不同，此接口不再重跑完整流程，
    而是仅调用 HumanFeedbackAgent 增量生成新版本假设。
    """
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")

    # 校验反馈类型
    valid_types = [ft.value for ft in FeedbackType]
    if payload.feedback_type not in valid_types:
        raise HTTPException(
            status_code=400,
            detail=f"无效反馈类型: {payload.feedback_type}，可选: {', '.join(valid_types)}",
        )

    # 保存反馈记录
    feedback = FeedbackRecord(
        task_id=task_id,
        feedback_type=payload.feedback_type,
        user_comment=payload.user_comment,
    )
    db.add(feedback)
    db.commit()
    db.refresh(feedback)

    # 重置任务状态
    task.status = TaskStatus.PENDING.value
    task.started_at = None
    task.finished_at = None
    db.add(task)
    db.commit()

    # 在后台线程中触发增量迭代
    thread = threading.Thread(
        target=_run_feedback_in_background,
        args=(task_id, payload.feedback_type, payload.user_comment),
        daemon=True,
    )
    thread.start()

    return feedback


@router.get("/{task_id}/feedbacks", response_model=list[FeedbackOut])
async def list_feedbacks(task_id: str, db: Session = Depends(get_db)):
    """查询任务的反馈历史。"""
    stmt = (
        select(FeedbackRecord)
        .where(FeedbackRecord.task_id == task_id)
        .order_by(FeedbackRecord.created_at.asc())
    )
    return db.execute(stmt).scalars().all()
