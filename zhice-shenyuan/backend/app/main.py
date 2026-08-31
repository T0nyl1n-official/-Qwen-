"""FastAPI 应用入口。

启动命令：
    cd backend
    uvicorn app.main:app --reload --port 8000

开发期 USE_MOCK_LLM=true 可完全离线运行。
访问 http://localhost:8000/docs 查看 OpenAPI 文档。
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from app import __app_name__, __version__
from app.api import (
    auth,
    debate,
    feedback,
    files,
    followup,
    hypotheses,
    knowledge,
    quick,
    report,
    tasks,
    events,
    projects,
)
from app.config import get_settings
from app.models import init_db
from app.schemas.settings import SettingsOut, SettingsUpdate, SettingsUpdateResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动时初始化数据库与默认数据。"""
    settings = get_settings()
    settings.ensure_dirs()
    init_db()
    # 初始化默认用户与项目（演示模式）
    from app.services.bootstrap import ensure_demo_data

    ensure_demo_data()
    yield
    # 关闭时无需特殊清理


settings = get_settings()

app = FastAPI(
    title=f"{__app_name__} 后端 API",
    description=(
        "基于 Qwen 多智能体协同的油气勘探多模态数据智能挖掘与科学假设自驱生成系统。\n\n"
        "## 比赛标准字段\n"
        "Problem Statement / Rationale / Technical Details / Datasets / Source / Target / "
        "Paper Title / Paper Abstract / Methods / Experiments / Results / References"
    ),
    version=__version__,
    lifespan=lifespan,
)

# ===== CORS =====
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.frontend_origin,
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:4173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ===== 令牌桶全局准入限流（防穿透与雪崩） =====
# 最后添加的中间件最先执行；放在 CORS 之后保证所有 /api 请求都被限流
from app.core.limiter import TokenBucketMiddleware

app.add_middleware(TokenBucketMiddleware)

# ===== 路由挂载 =====
app.include_router(auth.router, prefix="/api/auth", tags=["认证"])
app.include_router(knowledge.router, prefix="/api/knowledge", tags=["知识库管理"])
app.include_router(projects.router, prefix="/api/projects", tags=["项目"])
app.include_router(files.router, prefix="/api/files", tags=["文件"])
app.include_router(tasks.router, prefix="/api/tasks", tags=["任务"])
app.include_router(events.router, prefix="/api/tasks", tags=["事件流"])
app.include_router(hypotheses.router, prefix="/api/tasks", tags=["假设"])
app.include_router(report.router, prefix="/api/tasks", tags=["报告"])
app.include_router(feedback.router, prefix="/api/tasks", tags=["反馈"])
app.include_router(debate.router, prefix="/api/tasks", tags=["辩论"])
app.include_router(followup.router, prefix="/api/tasks", tags=["任务追问"])
app.include_router(quick.router, prefix="/api/quick", tags=["快速模式"])


@app.get("/", include_in_schema=False)
async def root():
    """根路径重定向到文档。"""
    return RedirectResponse(url="/docs")


@app.get("/api/health", tags=["健康检查"])
async def health():
    """健康检查。"""
    return {
        "status": "ok",
        "app": __app_name__,
        "version": __version__,
        "env": settings.app_env,
        "use_mock_llm": settings.use_mock_llm,
    }


@app.get("/api/meta", tags=["元信息"])
async def meta():
    """返回系统元信息（前端首页用）。"""
    from app.models.tables import ResearchDirection

    return {
        "app_name": __app_name__,
        "version": __version__,
        "subtitle": "基于 Qwen 多智能体协同的油气勘探多模态数据智能挖掘与科学假设自驱生成系统",
        "research_directions": [d.value for d in ResearchDirection],
        "capabilities": [
            {"key": "multimodal", "title": "多模态数据输入", "desc": "PDF 文献 / CSV 测井 / 地震剖面图 / 盆地说明"},
            {"key": "multi_agent", "title": "多智能体协同", "desc": "文献挖掘 / 数据分析 / 地质专家 / 假设生成 / 批判审稿 / 实验设计"},
            {"key": "hypothesis", "title": "科学假设生成", "desc": "12 字段标准化研究计划，证据链可追溯"},
            {"key": "human_loop", "title": "人在回路迭代", "desc": "反馈方向调整、补充文献、重新设计实验"},
        ],
        "highlights": [
            "国产 Qwen 大模型，通过阿里云百炼平台调用",
            "参考文献禁止虚构，只从上传文献或公开 DOI 引用",
            "Agent 辩论与 Critic 审查机制，提升假设质量",
            "可验证实验设计，提供 Baselines 与 Metrics",
        ],
    }


@app.get("/api/qwen/calls", tags=["Qwen 调用凭证"])
async def qwen_calls():
    """返回 Qwen 大模型调用记录（比赛凭证）。

    记录每次 chat / chat_json / vision 调用的：
    时间戳、模型名、prompt 摘要、输出摘要、Token 用量、延迟、模式（mock/real）、错误信息。

    注意：调用记录存储在内存中，后端重启后会清空。
    """
    from app.services.qwen_client import get_call_records

    records = get_call_records()
    return [r.__dict__ for r in records]


@app.get("/api/settings", tags=["设置"], response_model=SettingsOut)
async def get_settings_api():
    """返回当前配置（敏感字段脱敏）。"""
    return SettingsOut(
        use_mock_llm=settings.use_mock_llm,
        qwen_model=settings.qwen_model,
        qwen_vl_model=settings.qwen_vl_model,
        qwen_embed_model=settings.qwen_embed_model,
        qwen_timeout=settings.qwen_timeout,
        qwen_max_retries=settings.qwen_max_retries,
        dashscope_api_key_configured=bool(settings.dashscope_api_key),
    )


@app.put("/api/settings", tags=["设置"], response_model=SettingsUpdateResponse)
async def update_settings_api(payload: SettingsUpdate):
    """更新配置并写入 .env，强制重新初始化 Qwen 客户端。

    更新流程：
    1. 通过 update_settings 修改单例属性并写入 .env
    2. 调用 reset_qwen_client 强制重建客户端（新模式立即生效）
    3. 返回更新后的配置
    """
    from app.config import update_settings
    from app.services.qwen_client import reset_qwen_client

    update_settings(**payload.model_dump(exclude_unset=True))
    reset_qwen_client()

    return SettingsUpdateResponse(
        detail="设置已更新并强制应用",
        settings=SettingsOut(
            use_mock_llm=settings.use_mock_llm,
            qwen_model=settings.qwen_model,
            qwen_vl_model=settings.qwen_vl_model,
            qwen_embed_model=settings.qwen_embed_model,
            qwen_timeout=settings.qwen_timeout,
            qwen_max_retries=settings.qwen_max_retries,
            dashscope_api_key_configured=bool(settings.dashscope_api_key),
        ),
    )
