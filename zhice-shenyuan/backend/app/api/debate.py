"""辩论记录路由。"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.db import get_db
from app.models.tables import AgentRun, Hypothesis

router = APIRouter()


# 后端角色 → 前端角色映射
_ROLE_MAP = {
    "supporter": "supporter",
    "opponent": "opponent",
    "methodology_reviewer": "reviewer",
}


@router.get("/{task_id}/debate")
async def get_debate(task_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    """返回任务的三方辩论记录。

    从 AgentRun 表查询 debate agent 的输出，将后端角色映射为前端角色。
    若辩论尚未生成，返回 404，前端可 fallback 到硬编码模板。
    """
    stmt = (
        select(AgentRun)
        .where(
            AgentRun.task_id == task_id,
            AgentRun.agent_type == "debate",
        )
        .order_by(AgentRun.created_at.desc())
        .limit(1)
    )
    run = db.execute(stmt).scalar_one_or_none()
    if run is None:
        raise HTTPException(status_code=404, detail="暂无辩论记录")

    output = run.output_json or {}
    transcript: list[dict[str, Any]] = output.get("transcript", [])

    # 转换为前端 DebateMessage 格式
    messages: list[dict[str, Any]] = []
    for i, t in enumerate(transcript):
        role = _ROLE_MAP.get(t.get("role", ""), "reviewer")
        messages.append(
            {
                "id": i + 1,
                "role": role,
                "round": t.get("round", i // 3 + 1),
                "content": t.get("argument", ""),
                "timestamp": 0,
            }
        )

    return {
        "task_id": task_id,
        "hypothesis_id": output.get("hypothesis_id"),
        "hypothesis_version": output.get("hypothesis_version"),
        "rounds": output.get("rounds", len(messages) // 3),
        "messages": messages,
        "summary": output.get("summary", ""),
    }
