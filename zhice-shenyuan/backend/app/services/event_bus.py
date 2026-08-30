"""任务事件总线。

每个任务对应一个 asyncio.Queue, Agent 执行时推送事件, 
SSE 接口消费事件推送给前端。

事件类型：
- task_start
- agent_start
- agent_progress
- agent_end
- task_end
- error

事件同时持久化到数据库 (TaskEventRecord 表) , 
便于历史任务的事件流回放。
"""

import asyncio
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from typing import Any

from loguru import logger


@dataclass
class TaskEvent:
    """单个任务事件。"""

    event: str
    task_id: str
    agent_type: str | None = None
    agent_run_id: str | None = None
    status: str | None = None
    message: str | None = None
    payload: dict[str, Any] | None = None
    timestamp: str = ""

    def __post_init__(self):
        if not self.timestamp:
            self.timestamp = datetime.now(timezone.utc).isoformat()

    def to_sse_data(self) -> str:
        """转为 SSE data 字段内容（JSON）。"""
        return json.dumps(asdict(self), ensure_ascii=False)


# ===== 全局事件队列管理 =====
# task_id -> asyncio.Queue
_event_queues: dict[str, asyncio.Queue[TaskEvent | None]] = {}
# None 作为结束哨兵


def get_event_queue(task_id: str) -> asyncio.Queue[TaskEvent | None]:
    """获取（或创建）任务的事件队列。"""
    if task_id not in _event_queues:
        _event_queues[task_id] = asyncio.Queue(maxsize=1000)
    return _event_queues[task_id]


def _persist_event(event: TaskEvent) -> None:
    """将事件持久化到数据库（独立 Session, 避免线程问题）。

    持久化失败不影响事件推送, 仅记录警告。
    """
    try:
        from app.models.db import SessionLocal
        from app.models.tables import TaskEventRecord

        db = SessionLocal()
        try:
            record = TaskEventRecord(
                task_id=event.task_id,
                event=event.event,
                agent_type=event.agent_type,
                agent_run_id=event.agent_run_id,
                status=event.status,
                message=event.message,
                payload_json=json.dumps(event.payload, ensure_ascii=False)
                if event.payload
                else None,
            )
            db.add(record)
            db.commit()
        finally:
            db.close()
    except Exception as e:
        logger.warning(f"事件持久化失败（不影响推送）: {e}")


async def emit_event(event: TaskEvent) -> None:
    """推送事件到对应任务的队列, 并持久化到数据库。"""
    queue = get_event_queue(event.task_id)
    try:
        queue.put_nowait(event)
    except asyncio.QueueFull:
        logger.warning(f"任务 {event.task_id} 事件队列已满, 丢弃事件: {event.event}")
    # 持久化到数据库（用于历史回放）
    _persist_event(event)
    logger.debug(
        f"[事件] task={event.task_id} | event={event.event} | "
        f"agent={event.agent_type} | status={event.status}"
    )


async def emit_end_signal(task_id: str) -> None:
    """推送结束哨兵, SSE 消费后关闭连接。"""
    queue = get_event_queue(task_id)
    await queue.put(None)


def clear_event_queue(task_id: str) -> None:
    """清理任务的事件队列。"""
    _event_queues.pop(task_id, None)


def queue_size(task_id: str) -> int:
    """返回队列中待处理事件数。"""
    return _event_queues[task_id].qsize() if task_id in _event_queues else 0
