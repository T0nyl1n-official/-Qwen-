"""数据表模型定义。

严格对齐比赛要求的 12 个标准字段：
Problem Statement / Rationale / Technical Details / Datasets / Source / Target /
Paper Title / Paper Abstract / Methods / Experiments / Results / References
"""

import uuid
from datetime import datetime
from enum import Enum as PyEnum
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.models.db import Base


def _uuid() -> str:
    return uuid.uuid4().hex


# ===== 枚举 =====
class TaskStatus(str, PyEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    CANCELLED = "cancelled"


class AgentStatus(str, PyEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    CANCELLED = "cancelled"


class AgentType(str, PyEnum):
    ORCHESTRATOR = "orchestrator"
    LITERATURE_MINING = "literature_mining"
    DATA_PROFILING = "data_profiling"
    GEO_EXPERT = "geo_expert"
    HYPOTHESIS_GENERATOR = "hypothesis_generator"
    CRITIC = "critic"
    EXPERIMENT_DESIGNER = "experiment_designer"
    REPORT_WRITER = "report_writer"
    HUMAN_FEEDBACK = "human_feedback"
    DEBATE = "debate"


class FileType(str, PyEnum):
    PDF = "pdf"
    CSV = "csv"
    EXCEL = "excel"
    IMAGE = "image"
    TEXT = "text"
    SEG_Y = "seg_y"
    OTHER = "other"


class ResearchDirection(str, PyEnum):
    RESERVOIR_PREDICTION = "储层预测"
    HYDROCARBON_IDENTIFICATION = "油气藏识别"
    SWEET_SPOT_PREDICTION = "甜点区预测"
    ANOMALY_DETECTION = "异常地质体识别"
    EXPLORATION_RISK = "勘探风险评估"
    CUSTOM = "自定义方向"


class FeedbackType(str, PyEnum):
    MORE_GEOLOGICAL = "更偏地质机制"
    MORE_ENGINEERING = "更偏工程验证"
    INCREASE_NOVELTY = "提高创新性"
    ADD_REFERENCES = "补充参考文献"
    REDESIGN_EXPERIMENT = "重新设计实验"


# ===== 表 =====
class User(Base):
    """用户（支持管理员 / 非管理员角色，JWT 认证）。"""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    display_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # 角色：admin=管理员（可修改知识库）| user=非管理员（不可查看/修改知识库）
    role: Mapped[str] = mapped_column(String(16), default="user", index=True)
    # 密码哈希（PBKDF2-SHA256，格式 pbkdf2_sha256$salt$digest）
    password_hash: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    projects: Mapped[list["Project"]] = relationship(back_populates="user")


class Project(Base):
    """研究项目。"""

    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("users.id"), index=True
    )
    name: Mapped[str] = mapped_column(String(256))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    user: Mapped["User"] = relationship(back_populates="projects")
    files: Mapped[list["FileRecord"]] = relationship(back_populates="project")
    tasks: Mapped[list["Task"]] = relationship(back_populates="project")


class FileRecord(Base):
    """上传文件元信息。"""

    __tablename__ = "files"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("projects.id"), index=True
    )
    filename: Mapped[str] = mapped_column(String(256))
    stored_path: Mapped[str] = mapped_column(String(512))
    file_type: Mapped[str] = mapped_column(String(16), index=True)
    size: Mapped[int] = mapped_column(Integer)
    mime_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    parsed: Mapped[bool] = mapped_column(Boolean, default=False)
    parsed_path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    project: Mapped["Project"] = relationship(back_populates="files")
    chunks: Mapped[list["DocumentChunk"]] = relationship(back_populates="file")


class Task(Base):
    """AI Scientist 分析任务。"""

    __tablename__ = "tasks"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    # 专属任务编码（形如 T-20260830-0001），便于用户区分任务
    task_code: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    project_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("projects.id"), index=True
    )
    title: Mapped[str] = mapped_column(String(256))
    research_question: Mapped[str] = mapped_column(Text)
    direction: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(
        String(16), default=TaskStatus.PENDING.value, index=True
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    project: Mapped["Project"] = relationship(back_populates="tasks")
    agent_runs: Mapped[list["AgentRun"]] = relationship(back_populates="task")
    evidence: Mapped[list["Evidence"]] = relationship(back_populates="task")
    hypotheses: Mapped[list["Hypothesis"]] = relationship(back_populates="task")
    report: Mapped["Report | None"] = relationship(back_populates="task")
    feedbacks: Mapped[list["FeedbackRecord"]] = relationship(back_populates="task")
    followups: Mapped[list["TaskFollowup"]] = relationship(back_populates="task")


class AgentRun(Base):
    """单个 Agent 执行记录。"""

    __tablename__ = "agent_runs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("tasks.id"), index=True
    )
    agent_type: Mapped[str] = mapped_column(String(32), index=True)
    status: Mapped[str] = mapped_column(String(16), default=AgentStatus.PENDING.value)
    input_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    output_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    input_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    output_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    token_usage: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    task: Mapped["Task"] = relationship(back_populates="agent_runs")


class Evidence(Base):
    """证据链条目（绑定真实来源片段，禁止虚构）。"""

    __tablename__ = "evidence"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("tasks.id"), index=True
    )
    file_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("files.id"), nullable=True, index=True
    )
    chunk_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("document_chunks.id"), nullable=True
    )
    evidence_type: Mapped[str] = mapped_column(String(32))
    # 文献/数据/图表/地质知识
    content: Mapped[str] = mapped_column(Text)
    source_title: Mapped[str | None] = mapped_column(String(512), nullable=True)
    source_authors: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_doi: Mapped[str | None] = mapped_column(String(256), nullable=True)
    source_page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    task: Mapped["Task"] = relationship(back_populates="evidence")


class Hypothesis(Base):
    """科学假设。

    严格对齐比赛 12 个标准字段。
    """

    __tablename__ = "hypotheses"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("tasks.id"), index=True
    )
    title: Mapped[str] = mapped_column(String(512))
    version: Mapped[int] = mapped_column(Integer, default=1)
    is_latest: Mapped[bool] = mapped_column(Boolean, default=True, index=True)

    # ===== 比赛 12 个标准字段 =====
    problem_statement: Mapped[str] = mapped_column(Text)
    rationale: Mapped[str] = mapped_column(Text)
    technical_details: Mapped[str] = mapped_column(Text)
    datasets: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)
    target: Mapped[str] = mapped_column(Text)
    paper_title: Mapped[str] = mapped_column(String(512))
    paper_abstract: Mapped[str] = mapped_column(Text)
    methods: Mapped[str] = mapped_column(Text)
    experiments: Mapped[str] = mapped_column(Text)
    results: Mapped[str] = mapped_column(Text)
    references: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)

    # ===== 评分（第 3 阶段填充） =====
    scores: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # {novelty, verifiability, evidence_strength, application_potential}

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    task: Mapped["Task"] = relationship(back_populates="hypotheses")


class Report(Base):
    """最终《科学假设与研究计划》报告。"""

    __tablename__ = "reports"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("tasks.id"), unique=True, index=True
    )
    hypothesis_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("hypotheses.id")
    )
    markdown_content: Mapped[str] = mapped_column(Text)
    full_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    task: Mapped["Task"] = relationship(back_populates="report")


class FeedbackRecord(Base):
    """人在回路反馈记录。"""

    __tablename__ = "feedbacks"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("tasks.id"), index=True
    )
    feedback_type: Mapped[str] = mapped_column(String(32))
    user_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    new_hypothesis_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("hypotheses.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    task: Mapped["Task"] = relationship(back_populates="feedbacks")


class TaskEventRecord(Base):
    """任务事件持久化记录。

    用于历史任务的事件流回放。emit_event 时同步写入。
    """

    __tablename__ = "task_events"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("tasks.id"), index=True
    )
    event: Mapped[str] = mapped_column(String(50), index=True)
    agent_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    agent_run_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class DocumentChunk(Base):
    """文档分块（用于 RAG 检索）。"""

    __tablename__ = "document_chunks"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    file_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("files.id"), index=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer)
    section: Mapped[str | None] = mapped_column(String(256), nullable=True)
    content: Mapped[str] = mapped_column(Text)
    embedding_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # FAISS 向量索引中的位置
    faiss_idx: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    file: Mapped["FileRecord"] = relationship(back_populates="chunks")


class QuickSession(Base):
    """快速模式对话会话（类豆包问答）。

    保存对话的"压缩记忆"（summary）与已压缩消息计数，
    实现 context 记忆 + 摘要压缩：早期对话被压缩为摘要，
    近期对话保留原文作为上下文。
    """

    __tablename__ = "quick_sessions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    title: Mapped[str] = mapped_column(String(256), default="新对话")
    # 压缩后的早期对话摘要（context 压缩记忆）
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 已被折叠进 summary 的消息条数（避免重复压缩）
    compressed_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    messages: Mapped[list["QuickMessage"]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )


class QuickMessage(Base):
    """快速模式对话消息。"""

    __tablename__ = "quick_messages"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("quick_sessions.id"), index=True
    )
    role: Mapped[str] = mapped_column(String(16))  # user / assistant
    content: Mapped[str] = mapped_column(Text)
    # 模型思考过程（与正文分离，前端以"深度思考"折叠块展示）
    thinking: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 本次回答引用的文献片段（content/score/metadata/rank）
    references: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSON, nullable=True
    )
    tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    session: Mapped["QuickSession"] = relationship(back_populates="messages")


class TaskFollowup(Base):
    """专家模式任务追问记录。

    在已完成任务上追加新的检索与问答，保留追问历史以支持连续追问。
    """

    __tablename__ = "task_followups"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    task_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("tasks.id"), index=True
    )
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    # 本次回答引用的文献片段（content/score/metadata/rank）
    references: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSON, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    task: Mapped["Task"] = relationship(back_populates="followups")


class KnowledgeItem(Base):
    """知识库条目。

    承载两路内容：
    - RAG 自学习（source='learned'）：RAG 检索到的内容自动分类入库，带相似去重
    - 管理员维护（source='manual'）：管理员在知识库管理页手工增删改

    向量（embedding）不存 SQLite，而存于内存 VectorStore（FAISS），
    仅用 content_hash 做精确指纹去重。
    """

    __tablename__ = "knowledge_items"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    # 自动分类结果（如 储层预测 / 油气藏识别 / 未分类 等）
    category: Mapped[str] = mapped_column(String(64), default="未分类", index=True)
    title: Mapped[str] = mapped_column(String(512), default="")
    content: Mapped[str] = mapped_column(Text)
    # 来源：learned=RAG 自学习 | manual=管理员手工维护
    source: Mapped[str] = mapped_column(String(16), default="manual", index=True)
    # 来源引用（如文献文件名/来源标题）
    source_ref: Mapped[str | None] = mapped_column(String(512), nullable=True)
    # 内容 SHA-256 指纹（精确去重）
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )
