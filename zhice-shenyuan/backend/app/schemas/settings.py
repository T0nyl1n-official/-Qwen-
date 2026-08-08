"""设置相关请求/响应模型。"""

from pydantic import BaseModel, Field


class SettingsOut(BaseModel):
    """当前配置响应（敏感字段脱敏）。"""

    use_mock_llm: bool
    qwen_model: str
    qwen_vl_model: str
    qwen_embed_model: str
    qwen_timeout: int
    qwen_max_retries: int
    dashscope_api_key_configured: bool = Field(
        ..., description="API Key 是否已配置（不返回明文）"
    )


class SettingsUpdate(BaseModel):
    """设置更新请求。

    所有字段可选，仅更新提供的字段。
    更新后自动写入 .env 并强制重置 Qwen 客户端。
    """

    use_mock_llm: bool | None = None
    qwen_model: str | None = None
    qwen_timeout: int | None = Field(default=None, ge=5, le=300)
    qwen_max_retries: int | None = Field(default=None, ge=0, le=10)
    dashscope_api_key: str | None = None


class SettingsUpdateResponse(BaseModel):
    """设置更新响应。"""

    detail: str
    settings: SettingsOut
