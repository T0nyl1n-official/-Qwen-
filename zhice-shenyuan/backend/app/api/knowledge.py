"""知识库管理路由（仅管理员）。

管理员可对知识库内容做 CRUD、向量检索与手动触发自学习；
非管理员（require_admin 依赖）一律 403，前端 header 也不展示入口。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from app.schemas.knowledge import (
    KnowledgeCreateIn,
    KnowledgeItemOut,
    KnowledgeLearnIn,
    KnowledgeLearnOut,
    KnowledgeSearchHit,
    KnowledgeSearchIn,
    KnowledgeStats,
    KnowledgeUpdateIn,
)
from app.services.knowledge_service import get_knowledge_service
from app.services.security import require_admin

router = APIRouter(dependencies=[Depends(require_admin)])

# 常见分类选项（供前端下拉）
CATEGORY_OPTIONS = [
    "储层预测",
    "油气藏识别",
    "甜点区预测",
    "异常地质体识别",
    "勘探风险评估",
    "断层识别",
    "沉积相分析",
    "构造演化",
    "地震解释",
    "测井解释",
    "实验设计",
    "方法/算法",
    "未分类",
]


@router.get("/categories/options", tags=["知识库管理"])
async def category_options():
    """返回知识库可用分类选项。"""
    return CATEGORY_OPTIONS


@router.get("/categories", response_model=list[KnowledgeStats], tags=["知识库管理"])
async def category_stats():
    """按分类统计条目数。"""
    return get_knowledge_service().stats()


@router.get("", response_model=list[KnowledgeItemOut], tags=["知识库管理"])
async def list_knowledge(
    category: str | None = Query(default=None, description="按分类过滤"),
    keyword: str | None = Query(default=None, description="标题/内容关键词搜索"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
):
    """分页查询知识库条目。"""
    result = get_knowledge_service().list_items(
        category=category, keyword=keyword, page=page, size=size
    )
    return result["items"]


@router.get("/count", tags=["知识库管理"])
async def knowledge_count():
    """返回知识库条目总数。"""
    return {"total": get_knowledge_service().count()}


@router.get("/{item_id}", response_model=KnowledgeItemOut, tags=["知识库管理"])
async def get_knowledge(item_id: str):
    """查询单条知识条目。"""
    item = get_knowledge_service().get_item(item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="知识条目不存在")
    return item


@router.post("", response_model=KnowledgeItemOut, tags=["知识库管理"])
async def create_knowledge(payload: KnowledgeCreateIn):
    """管理员新建知识条目（自动去重，重复则 409）。"""
    service = get_knowledge_service()
    try:
        result = service.create_item(
            content=payload.content,
            title=payload.title,
            category=payload.category,
            source_ref=payload.source_ref,
        )
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    item = service.get_item(result["item_id"])
    return item


@router.put("/{item_id}", response_model=KnowledgeItemOut, tags=["知识库管理"])
async def update_knowledge(item_id: str, payload: KnowledgeUpdateIn):
    """管理员更新知识条目。"""
    service = get_knowledge_service()
    item = service.update_item(
        item_id=item_id,
        category=payload.category,
        title=payload.title,
        content=payload.content,
        source_ref=payload.source_ref,
    )
    if item is None:
        raise HTTPException(status_code=404, detail="知识条目不存在")
    return item


@router.delete("/{item_id}", tags=["知识库管理"])
async def delete_knowledge(item_id: str):
    """管理员删除知识条目。"""
    if not get_knowledge_service().delete_item(item_id):
        raise HTTPException(status_code=404, detail="知识条目不存在")
    return {"detail": "知识条目已删除", "item_id": item_id}


@router.post("/search", response_model=list[KnowledgeSearchHit], tags=["知识库管理"])
async def search_knowledge(payload: KnowledgeSearchIn):
    """基于向量相似度检索知识库（演示 RAG 检索入口）。"""
    hits = get_knowledge_service().search(payload.query, k=payload.k)
    return [
        {
            "id": h["id"],
            "category": h["category"],
            "title": h["title"],
            "content": h["content"],
            "source": h["source"],
            "score": h["score"],
        }
        for h in hits
    ]


@router.post("/learn", response_model=KnowledgeLearnOut, tags=["知识库管理"])
async def learn_knowledge(payload: KnowledgeLearnIn):
    """手动触发自学习入库（演示 RAG 自学习：自动分类 + 去重）。"""
    result = get_knowledge_service().learn(
        content=payload.content,
        title=payload.title,
        category=payload.category,
        source="learned",
        source_ref=payload.source_ref,
    )
    return result
