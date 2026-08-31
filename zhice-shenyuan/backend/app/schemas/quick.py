"""快速模式对话 与 专家模式任务追问 的请求/响应模型。"""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


# ===== 快速模式（类豆包问答） =====
class QuickSessionIn(BaseModel):
    """创建对话会话请求。"""

    title: str | None = Field(default=None, max_length=256)


class QuickSessionOut(BaseModel):
    """对话会话信息。"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    # 压缩后的早期对话摘要
    summary: str | None = None
    # 已压缩进摘要的消息条数
    compressed_count: int = 0
    # 消息总数（含已压缩）
    message_count: int = 0
    created_at: datetime
    updated_at: datetime


class QuickMessageOut(BaseModel):
    """对话消息。"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    session_id: str
    role: str  # user / assistant
    content: str
    # 模型思考过程（与正文分离，可空）
    thinking: str | None = None
    references: list[dict[str, Any]] | None = None
    tokens: int | None = None
    created_at: datetime


class QuickChatIn(BaseModel):
    """发送一条问答请求。"""

    session_id: str = Field(..., description="对话会话 ID")
    question: str = Field(..., min_length=1, max_length=4000)
    # 可选：以哪些已完成专家任务的研究成果/记忆为基础进行探究与追问
    task_ids: list[str] = Field(default_factory=list, max_length=10)


class QuickChatOut(BaseModel):
    """问答响应。"""

    session_id: str
    answer: str
    # 模型思考过程（与正文分离，可空）
    thinking: str | None = None
    # 本次回答引用的文献片段
    references: list[dict[str, Any]] = Field(default_factory=list)
    # 是否发生了上下文压缩（早期对话被折叠为摘要）
    compressed: bool = False
    summary: str | None = None
    tokens: int | None = None
    message_count: int = 0


# ===== 专家模式任务追问 =====
class FollowupIn(BaseModel):
    """任务追问请求。"""

    question: str = Field(..., min_length=1, max_length=4000)


class FollowupOut(BaseModel):
    """任务追问记录。"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    task_id: str
    question: str
    answer: str
    references: list[dict[str, Any]] | None = None
    created_at: datetime
