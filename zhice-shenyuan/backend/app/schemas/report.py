"""报告相关响应模型。"""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class ReportOut(BaseModel):
    """《科学假设与研究计划》报告。"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    task_id: str
    hypothesis_id: str
    markdown_content: str
    full_json: dict[str, Any]
    version: int
    created_at: datetime


class ReportExportOut(BaseModel):
    """报告导出响应。"""

    task_id: str
    format: Literal["markdown", "pdf", "json"]
    download_url: str
    file_size: int
