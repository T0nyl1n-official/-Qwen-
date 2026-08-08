"""SSE 事件流路由。

通过 Server-Sent Events 实时推送 Agent 运行状态给前端。
同时提供历史事件查询端点，用于回放已完成任务的事件流。
"""

import asyncio
import json
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from app.models.db import SessionLocal, get_db
from app.models.tables import Task, TaskEventRecord, TaskStatus
from app.schemas.task import TaskEventOut
from app.services.event_bus import TaskEvent, get_event_queue, queue_size

router = APIRouter()


@router.get("/{task_id}/events/history", response_model=list[TaskEventOut])
async def list_task_events(task_id: str, db: Session = Depends(get_db)):
    """返回任务的历史事件列表（持久化存储）。

    用于前端加载已完成任务时回放事件流。
    """
    # 校验任务存在
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    stmt = (
        select(TaskEventRecord)
        .where(TaskEventRecord.task_id == task_id)
        .order_by(TaskEventRecord.timestamp.asc())
    )
    records = db.execute(stmt).scalars().all()
    # 将 payload_json 反序列化为 dict
    result: list[TaskEventOut] = []
    for r in records:
        payload = None
        if r.payload_json:
            try:
                payload = json.loads(r.payload_json)
            except json.JSONDecodeError:
                payload = None
        result.append(
            TaskEventOut(
                id=r.id,
                task_id=r.task_id,
                event=r.event,
                agent_type=r.agent_type,
                agent_run_id=r.agent_run_id,
                status=r.status,
                message=r.message,
                payload=payload,
                timestamp=r.timestamp,
            )
        )
    return result


@router.get("/{task_id}/events")
async def task_events(task_id: str, request: Request):
    """SSE 实时推送任务事件。

    前端使用 EventSource 监听：
        const es = new EventSource('/api/tasks/{task_id}/events');
        es.onmessage = (e) => { const event = JSON.parse(e.data); ... };
    """
    # 校验任务存在
    db = SessionLocal()
    try:
        task = db.get(Task, task_id)
        if task is None:
            # 关闭连接返回 404
            raise HTTPException(status_code=404, detail="任务不存在")
    finally:
        db.close()

    queue = get_event_queue(task_id)

    async def event_generator():
        """SSE 事件生成器。"""
        # 推送已结束任务的历史状态
        db = SessionLocal()
        try:
            task = db.get(Task, task_id)
            if task and task.status in (
                TaskStatus.SUCCESS.value,
                TaskStatus.FAILED.value,
                TaskStatus.CANCELLED.value,
            ):
                yield {
                    "event": "task_end",
                    "data": json.dumps(
                        {
                            "event": "task_end",
                            "task_id": task_id,
                            "status": task.status,
                            "message": f"任务已结束（{task.status}）",
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                            "cached": True,
                        },
                        ensure_ascii=False,
                    ),
                }
                return
        finally:
            db.close()

        # 实时事件流
        while True:
            # 检查客户端是否断开
            if await request.is_disconnected():
                break

            try:
                # 阻塞等待事件（1 秒超时，便于检查断开）
                event = await asyncio.wait_for(queue.get(), timeout=1.0)
            except asyncio.TimeoutError:
                # 推送心跳
                yield {
                    "event": "ping",
                    "data": json.dumps(
                        {
                            "event": "ping",
                            "task_id": task_id,
                            "queue_size": queue_size(task_id),
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                        },
                        ensure_ascii=False,
                    ),
                }
                continue

            # 结束哨兵
            if event is None:
                break

            yield {
                "event": event.event,
                "data": event.to_sse_data(),
            }

    return EventSourceResponse(event_generator())
