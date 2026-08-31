"""任务相关请求/响应模型。"""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class TaskCreateIn(BaseModel):
    """创建任务请求。"""

    project_id: str
    title: str = Field(..., min_length=1, max_length=256)
    research_question: str = Field(..., min_length=1)
    direction: str = Field(default="甜点区预测")
    # 可选：指定文件 id 列表
    file_ids: list[str] = Field(default_factory=list)


class TaskOut(BaseModel):
    """任务详情。"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    task_code: str | None = None
    project_id: str
    title: str
    research_question: str
    direction: str
    status: str
    error_message: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class AgentRunOut(BaseModel):
    """单个 Agent 执行记录。"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    task_id: str
    agent_type: str
    status: str
    input_summary: str | None = None
    output_summary: str | None = None
    output_json: dict[str, Any] | None = None
    token_usage: int | None = None
    error_message: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None


class AgentEvent(BaseModel):
    """SSE 推送的 Agent 事件。"""

    event: str = Field(..., description="事件类型：agent_start / agent_progress / agent_end / task_end / error")
    task_id: str
    agent_type: str | None = None
    agent_run_id: str | None = None
    status: str | None = None
    message: str | None = None
    payload: dict[str, Any] | None = None
    timestamp: str


class TaskEventOut(BaseModel):
    """任务事件历史记录（持久化存储的回放）。"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    task_id: str
    event: str
    agent_type: str | None = None
    agent_run_id: str | None = None
    status: str | None = None
    message: str | None = None
    payload: dict[str, Any] | None = None
    timestamp: datetime
