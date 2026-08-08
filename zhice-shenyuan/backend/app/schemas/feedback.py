"""人在回路反馈模型。"""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class FeedbackIn(BaseModel):
    """提交反馈请求。"""

    feedback_type: str = Field(
        ...,
        description="反馈类型：更偏地质机制 / 更偏工程验证 / 提高创新性 / 补充参考文献 / 重新设计实验",
    )
    user_comment: str | None = Field(default=None, max_length=2000)


class FeedbackOut(BaseModel):
    """反馈记录。"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    task_id: str
    feedback_type: str
    user_comment: str | None = None
    new_hypothesis_id: str | None = None
    created_at: datetime
