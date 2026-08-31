"""应用配置模块。

通过 Pydantic Settings 从环境变量加载配置，支持 .env 文件。
开发期 USE_MOCK_LLM=true 可完全离线运行，无需真实阿里云百炼 API Key。
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


# backend/ 根目录（即 app/ 的父目录）
BACKEND_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """全局配置。"""

    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ===== 应用 =====
    app_name: str = Field(default="智策深源", alias="APP_NAME")
    app_env: Literal["development", "staging", "production"] = Field(
        default="development", alias="APP_ENV"
    )
    app_debug: bool = Field(default=True, alias="APP_DEBUG")
    app_host: str = Field(default="0.0.0.0", alias="APP_HOST")
    app_port: int = Field(default=8000, alias="APP_PORT")

    # ===== Qwen / DashScope =====
    dashscope_api_key: str = Field(default="mock-for-development", alias="DASHSCOPE_API_KEY")
    qwen_model: str = Field(default="qwen-max", alias="QWEN_MODEL")
    qwen_vl_model: str = Field(default="qwen-vl-max", alias="QWEN_VL_MODEL")
    qwen_embed_model: str = Field(default="text-embedding-v2", alias="QWEN_EMBED_MODEL")
    qwen_timeout: int = Field(default=60, alias="QWEN_TIMEOUT")
    qwen_max_retries: int = Field(default=3, alias="QWEN_MAX_RETRIES")

    # ===== Mock 开关 =====
    use_mock_llm: bool = Field(default=True, alias="USE_MOCK_LLM")

    # ===== RAG 知识库（LangChain + HuggingFace 本地 embedding + FAISS） =====
    rag_enabled: bool = Field(default=False, alias="RAG_ENABLED")
    rag_faiss_dir: Path = Field(default=Path("data/rag_faiss_db"), alias="RAG_FAISS_DIR")
    rag_embed_model: str = Field(default="BAAI/bge-small-zh-v1.5", alias="RAG_EMBED_MODEL")
    # embedding 模型加载/下载超时（秒）；超时则自动降级为文本相似度去重
    rag_embed_timeout: int = Field(default=45, alias="RAG_EMBED_TIMEOUT")
    rag_top_k: int = Field(default=3, alias="RAG_TOP_K")
    hf_endpoint: str = Field(default="https://hf-mirror.com", alias="HF_ENDPOINT")

    # ===== CV 断层分割（PyTorch UNet） =====
    fault_model_path: Path | None = Field(default=None, alias="FAULT_MODEL_PATH")
    fault_device: Literal["auto", "cpu", "cuda"] = Field(default="auto", alias="FAULT_DEVICE")
    fault_threshold: float = Field(default=0.70, alias="FAULT_THRESHOLD")

    # ===== 数据库 =====
    database_url: str = Field(
        default="sqlite:///./data/zhice.db", alias="DATABASE_URL"
    )

    # ===== 文件存储 =====
    storage_dir: Path = Field(default=Path("./storage"), alias="STORAGE_DIR")
    parsed_dir: Path = Field(default=Path("./storage/parsed"), alias="PARSED_DIR")
    exports_dir: Path = Field(default=Path("./exports"), alias="EXPORTS_DIR")

    # ===== CORS =====
    frontend_origin: str = Field(
        default="http://localhost:5173", alias="FRONTEND_ORIGIN"
    )

    # ===== JWT 认证 =====
    jwt_secret: str = Field(
        default="zhice-shenyuan-dev-secret-change-me-in-prod", alias="JWT_SECRET"
    )
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    # 登录态有效期（分钟），默认 24 小时
    jwt_expire_minutes: int = Field(default=1440, alias="JWT_EXPIRE_MINUTES")

    # ===== 令牌桶限流（准入控制，防穿透与雪崩） =====
    # 全局 API 准入：容量 + 每秒补充速率（非常宽裕，仅在突发洪峰时触发 429）
    ratelimit_global_capacity: int = Field(
        default=500, alias="RATELIMIT_GLOBAL_CAPACITY"
    )
    ratelimit_global_refill: float = Field(
        default=200.0, alias="RATELIMIT_GLOBAL_REFILL"
    )
    # 认证接口（登录/注册）按 IP 单独限流：容量 + 每秒补充速率（防暴力破解）
    ratelimit_auth_capacity: int = Field(default=10, alias="RATELIMIT_AUTH_CAPACITY")
    ratelimit_auth_refill: float = Field(
        default=0.2, alias="RATELIMIT_AUTH_REFILL"
    )

    @property
    def sqlite_path(self) -> Path:
        """解析 SQLite 数据库文件绝对路径。"""
        # DATABASE_URL 形如 sqlite:///./data/zhice.db
        url = self.database_url
        if url.startswith("sqlite:///"):
            rel = url.replace("sqlite:///", "", 1)
            return (BACKEND_ROOT / rel).resolve()
        return BACKEND_ROOT / "data" / "zhice.db"

    @property
    def storage_abs(self) -> Path:
        """上传文件存储绝对路径。"""
        return self.storage_dir if self.storage_dir.is_absolute() else (BACKEND_ROOT / self.storage_dir)

    @property
    def parsed_abs(self) -> Path:
        """已解析文件存储绝对路径。"""
        return self.parsed_dir if self.parsed_dir.is_absolute() else (BACKEND_ROOT / self.parsed_dir)

    @property
    def exports_abs(self) -> Path:
        """导出报告输出绝对路径。"""
        return self.exports_dir if self.exports_dir.is_absolute() else (BACKEND_ROOT / self.exports_dir)

    @property
    def rag_faiss_abs(self) -> Path:
        """RAG FAISS 索引绝对路径。"""
        return self.rag_faiss_dir if self.rag_faiss_dir.is_absolute() else (BACKEND_ROOT / self.rag_faiss_dir)

    @property
    def fault_model_abs(self) -> Path | None:
        """CV 断层分割权重绝对路径（None=未配置/空值）。"""
        if self.fault_model_path is None:
            return None
        # 空字符串环境变量会被 pydantic 解析为 Path(".")，视为未配置
        if str(self.fault_model_path) in ("", "."):
            return None
        return self.fault_model_path if self.fault_model_path.is_absolute() else (BACKEND_ROOT / self.fault_model_path)

    def ensure_dirs(self) -> None:
        """确保运行时目录存在。"""
        self.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
        self.storage_abs.mkdir(parents=True, exist_ok=True)
        self.parsed_abs.mkdir(parents=True, exist_ok=True)
        self.exports_abs.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """单例获取配置。"""
    settings = Settings()
    settings.ensure_dirs()
    return settings


def update_settings(**kwargs) -> Settings:
    """运行时更新配置并写入 .env 文件。

    通过 setattr 直接修改单例属性（@lru_cache 保留同一对象引用），
    随后将全部配置写回 .env 文件实现持久化。

    Args:
        **kwargs: 要更新的配置项，键名与 Settings 字段一致
                  （如 use_mock_llm=True, qwen_model="qwen-plus"）

    Returns:
        更新后的 Settings 单例
    """
    settings = get_settings()
    for key, value in kwargs.items():
        if value is not None and hasattr(settings, key):
            setattr(settings, key, value)
    _write_env_file(settings)
    return settings


def _write_env_file(settings: Settings) -> None:
    """将当前配置写回 .env 文件（覆盖式写入，保留注释模板）。

    仅写入可由用户调整的字段，其他字段（如路径）保持不变。
    """
    env_path = BACKEND_ROOT / ".env"
    lines = [
        "# ===== 智策深源 后端环境变量（由设置面板自动写入）=====",
        "",
        "# ===== 阿里云百炼 / DashScope Qwen 调用 =====",
        f"DASHSCOPE_API_KEY={settings.dashscope_api_key}",
        f"QWEN_MODEL={settings.qwen_model}",
        f"QWEN_VL_MODEL={settings.qwen_vl_model}",
        f"QWEN_EMBED_MODEL={settings.qwen_embed_model}",
        f"QWEN_TIMEOUT={settings.qwen_timeout}",
        f"QWEN_MAX_RETRIES={settings.qwen_max_retries}",
        "",
        "# ===== Mock 模式开关 =====",
        f"USE_MOCK_LLM={'true' if settings.use_mock_llm else 'false'}",
        "",
        "# ===== RAG 知识库 =====",
        f"RAG_ENABLED={'true' if settings.rag_enabled else 'false'}",
        f"RAG_FAISS_DIR={settings.rag_faiss_dir}",
        f"RAG_EMBED_MODEL={settings.rag_embed_model}",
        f"RAG_TOP_K={settings.rag_top_k}",
        f"HF_ENDPOINT={settings.hf_endpoint}",
        "",
        "# ===== CV 断层分割 =====",
        f"FAULT_MODEL_PATH={settings.fault_model_path or ''}",
        f"FAULT_DEVICE={settings.fault_device}",
        f"FAULT_THRESHOLD={settings.fault_threshold}",
        "",
        "# ===== 数据库 =====",
        f"DATABASE_URL={settings.database_url}",
        "",
        "# ===== 文件存储 =====",
        f"STORAGE_DIR={settings.storage_dir}",
        f"PARSED_DIR={settings.parsed_dir}",
        f"EXPORTS_DIR={settings.exports_dir}",
        "",
        "# ===== CORS =====",
        f"FRONTEND_ORIGIN={settings.frontend_origin}",
        "",
        "# ===== JWT 认证 =====",
        f"JWT_SECRET={settings.jwt_secret}",
        f"JWT_ALGORITHM={settings.jwt_algorithm}",
        f"JWT_EXPIRE_MINUTES={settings.jwt_expire_minutes}",
        "",
        "# ===== 令牌桶限流（准入控制） =====",
        f"RATELIMIT_GLOBAL_CAPACITY={settings.ratelimit_global_capacity}",
        f"RATELIMIT_GLOBAL_REFILL={settings.ratelimit_global_refill}",
        f"RATELIMIT_AUTH_CAPACITY={settings.ratelimit_auth_capacity}",
        f"RATELIMIT_AUTH_REFILL={settings.ratelimit_auth_refill}",
        "",
        "# ===== 应用 =====",
        f"APP_NAME={settings.app_name}",
        f"APP_ENV={settings.app_env}",
        f"APP_DEBUG={'true' if settings.app_debug else 'false'}",
        f"APP_HOST={settings.app_host}",
        f"APP_PORT={settings.app_port}",
        "",
    ]
    env_path.write_text("\n".join(lines), encoding="utf-8")
