"""假设相关响应模型。

严格对齐比赛 12 个标准字段。
"""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ReferenceItem(BaseModel):
    """单条参考文献（只允许真实文献，禁止虚构）。"""

    title: str
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    journal: str | None = None
    doi: str | None = None
    url: str | None = None
    # 关联的证据 id
    evidence_id: str | None = None


class HypothesisScoreOut(BaseModel):
    """假设评分（第 3 阶段）。"""

    novelty: float = Field(ge=0, le=100, description="创新性")
    verifiability: float = Field(ge=0, le=100, description="可验证性")
    evidence_strength: float = Field(ge=0, le=100, description="证据强度")
    application_potential: float = Field(ge=0, le=100, description="应用潜力")
    overall: float = Field(ge=0, le=100, description="综合得分")


class HypothesisOut(BaseModel):
    """假设详情（含比赛 12 个标准字段）。"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    task_id: str
    title: str
    version: int
    is_latest: bool

    # ===== 比赛 12 个标准字段 =====
    problem_statement: str
    rationale: str
    technical_details: str
    datasets: str
    source: str
    target: str
    paper_title: str
    paper_abstract: str
    methods: str
    experiments: str
    results: str
    references: list[dict[str, Any]]

    # ===== 评分（第 3 阶段） =====
    scores: dict[str, Any] | None = None

    created_at: datetime
