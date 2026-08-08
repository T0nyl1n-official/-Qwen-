"""Agent 基类与上下文。

所有 Agent 继承 BaseAgent，实现 run() 方法。
执行过程中通过事件总线推送进度事件。
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from loguru import logger
from sqlalchemy.orm import Session

from app.models.tables import AgentRun, AgentStatus, AgentType, Task
from app.services.event_bus import TaskEvent, emit_event
from app.services.qwen_client import get_qwen_client


@dataclass
class AgentContext:
    """Agent 执行上下文。"""

    task: Task
    db: Session
    # 已解析的文件结果列表 [{file_id, filename, file_type, parsed}]
    parsed_files: list[dict[str, Any]] = field(default_factory=list)
    # 上游 Agent 输出
    upstream_results: dict[str, Any] = field(default_factory=dict)
    # 任务研究问题
    research_question: str = ""
    direction: str = ""


@dataclass
class AgentResult:
    """Agent 执行结果。"""

    agent_type: str
    status: str = AgentStatus.SUCCESS.value
    output: dict[str, Any] = field(default_factory=dict)
    summary: str = ""
    error: str | None = None


class BaseAgent(ABC):
    """Agent 抽象基类。"""

    agent_type: AgentType
    display_name: str

    def __init__(self, context: AgentContext) -> None:
        self.context = context
        self.task = context.task
        self.db = context.db
        self.qwen = get_qwen_client()

    async def execute(self) -> AgentResult:
        """执行 Agent（含事件推送与状态记录）。"""
        # 检查任务是否已被取消
        from app.services.task_runner import is_task_cancelled

        if is_task_cancelled(self.task.id):
            logger.warning(
                f"Agent [{self.agent_type.value}] 跳过执行：任务已取消 | task={self.task.id}"
            )
            return AgentResult(
                agent_type=self.agent_type.value,
                status=AgentStatus.CANCELLED.value,
                summary="任务已取消，Agent 跳过执行",
            )

        # 创建 AgentRun 记录
        agent_run = AgentRun(
            task_id=self.task.id,
            agent_type=self.agent_type.value,
            status=AgentStatus.RUNNING.value,
            started_at=datetime.now(timezone.utc),
            input_summary=self._build_input_summary(),
        )
        self.db.add(agent_run)
        self.db.commit()
        self.db.refresh(agent_run)

        # 推送 agent_start 事件
        await emit_event(
            TaskEvent(
                event="agent_start",
                task_id=self.task.id,
                agent_type=self.agent_type.value,
                agent_run_id=agent_run.id,
                status=AgentStatus.RUNNING.value,
                message=f"{self.display_name} 启动",
                payload={"display_name": self.display_name},
            )
        )

        try:
            # 执行具体逻辑
            result = await self.run()

            # 更新 AgentRun
            agent_run.status = result.status
            agent_run.output_summary = result.summary
            agent_run.output_json = result.output
            agent_run.finished_at = datetime.now(timezone.utc)
            self.db.add(agent_run)
            self.db.commit()

            # 推送 agent_end 事件
            await emit_event(
                TaskEvent(
                    event="agent_end",
                    task_id=self.task.id,
                    agent_type=self.agent_type.value,
                    agent_run_id=agent_run.id,
                    status=result.status,
                    message=result.summary or f"{self.display_name} 完成",
                    payload=result.output,
                )
            )

            logger.info(
                f"Agent [{self.agent_type.value}] 完成 | task={self.task.id} | status={result.status}"
            )
            return result

        except Exception as e:
            logger.exception(
                f"Agent [{self.agent_type.value}] 异常 | task={self.task.id} | {e}"
            )
            # 更新 AgentRun 为失败
            agent_run.status = AgentStatus.FAILED.value
            agent_run.error_message = str(e)
            agent_run.finished_at = datetime.now(timezone.utc)
            self.db.add(agent_run)
            self.db.commit()

            # 推送 error 事件
            await emit_event(
                TaskEvent(
                    event="error",
                    task_id=self.task.id,
                    agent_type=self.agent_type.value,
                    agent_run_id=agent_run.id,
                    status=AgentStatus.FAILED.value,
                    message=f"{self.display_name} 执行失败: {e}",
                )
            )
            return AgentResult(
                agent_type=self.agent_type.value,
                status=AgentStatus.FAILED.value,
                error=str(e),
            )

    @abstractmethod
    async def run(self) -> AgentResult:
        """子类实现具体逻辑。"""
        ...

    def _build_input_summary(self) -> str:
        """构建输入摘要。"""
        parts = [
            f"研究问题: {self.context.research_question[:200]}",
            f"研究方向: {self.context.direction}",
            f"已解析文件数: {len(self.context.parsed_files)}",
        ]
        return " | ".join(parts)
