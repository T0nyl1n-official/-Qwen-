"""任务执行器。

编排 3 个核心 Agent：
1. 文献挖掘 Agent（解析文件 + 提取证据）
2. 假设生成 Agent（基于证据生成 12 字段假设）
3. 报告生成 Agent（输出标准 Markdown 报告）

每个 Agent 执行时通过事件总线推送进度，
任务完成后更新 Task 状态。

LangGraph 在第 2 阶段替换为完整状态机编排。
"""

import asyncio
import threading
from datetime import datetime, timezone
from typing import Any

from loguru import logger
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents import (
    AgentContext,
    HypothesisGeneratorAgent,
    LiteratureMiningAgent,
    ReportWriterAgent,
)
from app.models.db import SessionLocal
from app.models.tables import FileRecord, Task, TaskStatus
from app.services.event_bus import TaskEvent, clear_event_queue, emit_end_signal, emit_event
from app.services.file_parser import load_parsed_result, parse_file


# ===== 任务取消标志管理 =====
# 每个 task_id 对应一个 threading.Event，set() 表示已取消
_cancel_events: dict[str, threading.Event] = {}
_cancel_lock = threading.Lock()


def get_cancel_event(task_id: str) -> threading.Event:
    """获取（或创建）任务的取消事件标志。"""
    with _cancel_lock:
        if task_id not in _cancel_events:
            _cancel_events[task_id] = threading.Event()
        return _cancel_events[task_id]


def cancel_task_flag(task_id: str) -> None:
    """设置任务取消标志。"""
    get_cancel_event(task_id).set()
    logger.warning(f"任务 {task_id} 已收到取消标志")


def is_task_cancelled(task_id: str) -> bool:
    """检查任务是否已被取消。"""
    event = _cancel_events.get(task_id)
    return event is not None and event.is_set()


def clear_cancel_event(task_id: str) -> None:
    """清理任务取消标志（任务完成后调用）。"""
    with _cancel_lock:
        _cancel_events.pop(task_id, None)


async def run_task(task_id: str) -> None:
    """异步执行任务（在后台线程中运行）。

    Args:
        task_id: 任务 ID
    """
    logger.info(f"开始执行任务: {task_id}")

    # 推送 task_start 事件
    await emit_event(
        TaskEvent(
            event="task_start",
            task_id=task_id,
            status=TaskStatus.RUNNING.value,
            message="任务启动",
        )
    )

    db = SessionLocal()
    try:
        # 更新任务状态
        task = db.get(Task, task_id)
        if task is None:
            logger.error(f"任务不存在: {task_id}")
            await emit_event(
                TaskEvent(
                    event="error",
                    task_id=task_id,
                    message=f"任务不存在: {task_id}",
                )
            )
            await emit_end_signal(task_id)
            return

        task.status = TaskStatus.RUNNING.value
        task.started_at = datetime.now(timezone.utc)
        db.add(task)
        db.commit()

        # ===== 阶段 0：解析文件 =====
        parsed_files = await _parse_all_files(task, db)

        # ===== 阶段 1：文献挖掘 Agent =====
        context = AgentContext(
            task=task,
            db=db,
            parsed_files=parsed_files,
            research_question=task.research_question,
            direction=task.direction,
        )

        literature_agent = LiteratureMiningAgent(context)
        lit_result = await literature_agent.execute()
        context.upstream_results["literature_mining"] = lit_result.output

        # 刷新 task 对象（避免 session 失效）
        db.refresh(task)

        # ===== 阶段 2：假设生成 Agent =====
        hypothesis_agent = HypothesisGeneratorAgent(context)
        hyp_result = await hypothesis_agent.execute()
        context.upstream_results["hypothesis_generator"] = hyp_result.output

        db.refresh(task)

        # ===== 阶段 3：报告生成 Agent =====
        report_agent = ReportWriterAgent(context)
        rep_result = await report_agent.execute()
        context.upstream_results["report_writer"] = rep_result.output

        # ===== 完成 =====
        db.refresh(task)
        task.status = TaskStatus.SUCCESS.value
        task.finished_at = datetime.now(timezone.utc)
        task.error_message = None
        db.add(task)
        db.commit()

        await emit_event(
            TaskEvent(
                event="task_end",
                task_id=task_id,
                status=TaskStatus.SUCCESS.value,
                message="任务完成",
                payload={
                    "literature": lit_result.output,
                    "hypothesis": hyp_result.output,
                    "report": rep_result.output,
                },
            )
        )
        logger.info(f"任务完成: {task_id}")

    except Exception as e:
        logger.exception(f"任务执行失败: {task_id} | {e}")
        # 更新任务状态为失败
        try:
            task = db.get(Task, task_id)
            if task:
                task.status = TaskStatus.FAILED.value
                task.error_message = str(e)[:1000]
                task.finished_at = datetime.now(timezone.utc)
                db.add(task)
                db.commit()
        except Exception:
            pass

        await emit_event(
            TaskEvent(
                event="error",
                task_id=task_id,
                status=TaskStatus.FAILED.value,
                message=f"任务执行失败: {e}",
            )
        )
        await emit_event(
            TaskEvent(
                event="task_end",
                task_id=task_id,
                status=TaskStatus.FAILED.value,
                message=f"任务失败: {e}",
            )
        )

    finally:
        db.close()
        # 推送结束哨兵，SSE 关闭连接
        await emit_end_signal(task_id)
        # 延迟清理队列，让 SSE 有机会读取最后的事件
        asyncio.get_event_loop().call_later(
            30, lambda: clear_event_queue(task_id)
        )


async def _parse_all_files(task: Task, db: Session) -> list[dict[str, Any]]:
    """解析任务关联的所有文件。"""
    stmt = select(FileRecord).where(FileRecord.project_id == task.project_id)
    files = db.execute(stmt).scalars().all()

    parsed_files: list[dict[str, Any]] = []
    for f in files:
        file_info: dict[str, Any] = {
            "file_id": f.id,
            "filename": f.filename,
            "file_type": f.file_type,
            "stored_path": f.stored_path,
            "parsed": None,
        }
        # 优先加载已解析结果
        if f.parsed:
            result = load_parsed_result(f)
            if result is None:
                # 解析结果丢失，重新解析
                try:
                    result = await parse_file(f, db)
                except Exception as e:
                    logger.warning(f"重新解析失败 {f.filename}: {e}")
                    result = {}
        else:
            # 未解析，触发解析
            try:
                result = await parse_file(f, db)
            except Exception as e:
                logger.warning(f"解析失败 {f.filename}: {e}")
                result = {"parse_error": str(e)}

        file_info["parsed"] = result
        parsed_files.append(file_info)

    return parsed_files


def run_task_in_background(task_id: str) -> None:
    """在后台启动任务（同步入口，供 BackgroundTasks 调用）。

    优先使用 LangGraph 编排（run_graph），不可用时回退到手动编排（run_task）。
    创建新的 event loop 执行异步任务。
    """
    try:
        # 尝试使用 LangGraph 编排
        try:
            from app.agents.graph import run_graph

            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                loop.run_until_complete(run_graph(task_id))
            finally:
                loop.close()
            return
        except ImportError:
            pass

        # 回退到手动编排
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(run_task(task_id))
        finally:
            loop.close()
    except Exception as e:
        logger.exception(f"后台任务异常: {e}")
