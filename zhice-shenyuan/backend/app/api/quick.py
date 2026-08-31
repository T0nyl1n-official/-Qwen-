"""快速模式（类豆包问答）路由。"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.db import get_db
from app.models.tables import QuickMessage, QuickSession
from app.schemas.quick import (
    QuickChatIn,
    QuickChatOut,
    QuickMessageOut,
    QuickSessionIn,
    QuickSessionOut,
)
from app.services.quick_qa_service import get_quick_qa_service

router = APIRouter()


@router.post("/sessions", response_model=QuickSessionOut)
async def create_session(
    payload: QuickSessionIn | None = None,
    db: Session = Depends(get_db),
):
    """创建新的对话会话。"""
    session = QuickSession(
        title=(payload.title if payload and payload.title else "新对话")
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


@router.get("/sessions", response_model=list[QuickSessionOut])
async def list_sessions(db: Session = Depends(get_db)):
    """查询对话会话列表（按更新时间倒序）。"""
    stmt = (
        select(QuickSession)
        .order_by(QuickSession.updated_at.desc(), QuickSession.created_at.desc())
    )
    sessions = db.execute(stmt).scalars().all()
    result = []
    for s in sessions:
        count = db.query(QuickMessage).filter(
            QuickMessage.session_id == s.id
        ).count()
        out = QuickSessionOut.model_validate(s)
        out.message_count = count
        result.append(out)
    return result


@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str, db: Session = Depends(get_db)):
    """删除对话会话及其全部消息。"""
    session = db.get(QuickSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    db.delete(session)
    db.commit()
    return {"detail": "会话已删除", "session_id": session_id}


@router.get("/sessions/{session_id}/messages", response_model=list[QuickMessageOut])
async def list_messages(session_id: str, db: Session = Depends(get_db)):
    """查询会话的全部消息（按时间升序）。"""
    session = db.get(QuickSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    stmt = (
        select(QuickMessage)
        .where(QuickMessage.session_id == session_id)
        .order_by(QuickMessage.created_at.asc(), QuickMessage.id.asc())
    )
    return db.execute(stmt).scalars().all()


@router.post("/chat", response_model=QuickChatOut)
async def chat(payload: QuickChatIn):
    """发送一条问答（RAG 检索增强 + 对话记忆 + 上下文压缩 + 任务成果记忆）。"""
    service = get_quick_qa_service()
    return await service.chat(payload.session_id, payload.question, payload.task_ids)
