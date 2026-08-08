"""文件相关响应模型。"""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict


class FileUploadOut(BaseModel):
    """文件上传响应。"""

    model_config = ConfigDict(from_attributes=True)

    file_id: str
    filename: str
    file_type: str
    size: int
    mime_type: str | None = None


class FileOut(BaseModel):
    """文件详情。"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    filename: str
    file_type: str
    size: int
    mime_type: str | None = None
    parsed: bool = False
    parsed_path: str | None = None
    metadata_json: dict[str, Any] | None = None
    created_at: datetime
