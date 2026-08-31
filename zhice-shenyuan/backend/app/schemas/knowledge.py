"""知识库相关 Pydantic Schema。"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class KnowledgeItemOut(BaseModel):
    """知识库条目输出。"""

    id: str
    category: str
    title: str
    content: str
    source: str  # learned / manual
    source_ref: str | None = None
    content_hash: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class KnowledgeCreateIn(BaseModel):
    """管理员新建知识条目。"""

    category: str | None = Field(default=None, description="留空则自动分类")
    title: str = Field(default="", max_length=512)
    content: str = Field(..., min_length=1)
    source_ref: str | None = Field(default=None, max_length=512)


class KnowledgeUpdateIn(BaseModel):
    """管理员更新知识条目。"""

    category: str | None = None
    title: str | None = None
    content: str | None = None
    source_ref: str | None = None


class KnowledgeLearnIn(BaseModel):
    """手动触发自学习入库（演示 RAG 自学习能力）。"""

    content: str = Field(..., min_length=1)
    category: str | None = None
    title: str = Field(default="", max_length=512)
    source_ref: str | None = Field(default=None, max_length=512)


class KnowledgeLearnOut(BaseModel):
    """自学习入库结果。"""

    added: bool
    reason: str  # added / exact_duplicate / similar_duplicate / empty
    category: str
    item_id: str | None = None
    score: float | None = None
    total: int = 0
    detail: str


class KnowledgeSearchIn(BaseModel):
    """向量检索请求。"""

    query: str = Field(..., min_length=1)
    k: int = Field(default=5, ge=1, le=20)


class KnowledgeSearchHit(BaseModel):
    """向量检索命中项。"""

    id: str
    category: str
    title: str
    content: str
    source: str
    score: float


class KnowledgeStats(BaseModel):
    """分类统计。"""

    category: str
    count: int
