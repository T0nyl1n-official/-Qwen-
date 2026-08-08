"""证据链响应模型。"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class EvidenceOut(BaseModel):
    """证据链条目。"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    task_id: str
    file_id: str | None = None
    chunk_id: str | None = None
    evidence_type: str
    content: str
    source_title: str | None = None
    source_authors: str | None = None
    source_year: int | None = None
    source_doi: str | None = None
    source_page: int | None = None
    confidence: float | None = None
    created_at: datetime
