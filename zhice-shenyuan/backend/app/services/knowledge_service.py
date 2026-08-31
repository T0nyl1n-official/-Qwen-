"""知识库服务：RAG 自学习入库 + 自动分类 + 相似去重 + 向量检索 + CRUD。

自学习能力（source='learned'）：
- RAG 检索到的文献片段可自动分类并入库（keyword 加权分类器）
- 入库前双重去重：
  1. 精确去重：内容 SHA-256 指纹，完全一致直接跳过
  2. 相似去重：向量余弦相似度 >= 阈值（默认 0.75）视为重复，跳过；
     embedding 不可用时降级为文本 SequenceMatcher 相似度，复用同一阈值
- 管理员可手工维护（source='manual'）：增删改查

技术说明：
- 向量使用与 RAG 相同的 HuggingFace 本地 embedding（BAAI/bge-small-zh-v1.5，512 维）
- 向量存于内存 VectorStore（FAISS），条目元数据存于 SQLite
- embedding 不可用（断网/未安装依赖）时自动降级：仅精确哈希去重，
  分类仍走关键词，向量检索返回空（CRUD 不受影响）
"""

from __future__ import annotations

import hashlib
import os
import re
import threading
from difflib import SequenceMatcher
from typing import Any

from loguru import logger
from sqlalchemy import func, or_, select

from app.config import get_settings
from app.models.db import SessionLocal
from app.models.tables import KnowledgeItem
from app.rag.vector_store import VectorStore

# 向量相似度去重阈值：与现有条目最大余弦相似度 >= 该值视为"相似重复"
# （embedding 不可用时，文本 SequenceMatcher 相似度也复用同一阈值判断）
DEDUP_THRESHOLD = 0.75
# 无分类命中时的兜底分类
DEFAULT_CATEGORY = "未分类"
# 知识向量维度（与 RAG embedding 模型 BAAI/bge-small-zh-v1.5 对齐）
KNOWLEDGE_DIM = 512

# 自动分类关键词表（按命中关键词数加权，取最高分分类）
CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "储层预测": ["储层", "孔隙度", "渗透率", "储层预测", "物性", "孔隙", "储集"],
    "油气藏识别": ["油气藏", "烃源岩", "油气", "烃类", "含油气", "油藏", "油气检测", "油气显示"],
    "甜点区预测": ["甜点", "甜点区", "优质储层", "有利区", "富集区"],
    "异常地质体识别": ["异常体", "异常地质", "亮点", "地震异常", "avo", "低频异常"],
    "勘探风险评估": ["勘探风险", "风险", "不确定性", "经济评价", "成本", "评估"],
    "断层识别": ["断层", "断裂", "裂缝", "断距", "断层封堵", "走滑", "断陷"],
    "沉积相分析": ["沉积", "相带", "三角洲", "河道", "砂体", "沉积相", "滨浅湖", "物源"],
    "构造演化": ["构造", "演化", "隆起", "坳陷", "盆地演化", "应力场", "构造运动"],
    "地震解释": ["地震", "振幅", "波阻抗", "反演", "属性", "相干", "曲率", "层位", "地震解释"],
    "测井解释": ["测井", "电阻率", "声波", "密度", "中子", "自然伽马", "井径", "测井解释"],
    "实验设计": ["实验", "试验", "正交", "对照", "模拟实验", "实验设计"],
    "方法/算法": ["神经网络", "机器学习", "深度学习", "算法", "模型", "卷积", "随机森林", "训练", "特征", "聚类"],
}


class KnowledgeService:
    """知识库服务（单例）。

    线程安全：embedding 模型加载与向量库构建均加锁；
    DB 写入使用 SessionLocal 独立会话。
    """

    def __init__(self) -> None:
        self._settings = get_settings()
        self._embeddings: Any = None
        # 模型加载失败/超时后置 True，避免每次请求都再次阻塞尝试下载
        self._embed_failed = False
        self._embed_lock = threading.Lock()
        self._store: VectorStore | None = None
        self._store_lock = threading.Lock()
        self._store_valid = False
        # 防断网：HuggingFace 镜像
        os.environ["HF_ENDPOINT"] = self._settings.hf_endpoint
        os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

    # ------------------------------------------------------------
    # Embedding（懒加载，加锁防并发重复加载；加载/下载有界超时，超时即降级）
    # ------------------------------------------------------------
    def _get_embeddings(self) -> Any:
        if self._embeddings is not None:
            return self._embeddings
        if self._embed_failed:
            return None
        with self._embed_lock:
            if self._embeddings is not None:
                return self._embeddings
            if self._embed_failed:
                return None
            try:
                # 在子线程中加载，主线程等待 rag_embed_timeout 秒；
                # 超时（如网络下载模型卡住）则标记失败并降级，不再阻塞后续请求
                result: dict[str, Any] = {"emb": None, "err": None}

                def _load() -> None:
                    try:
                        from langchain_huggingface import HuggingFaceEmbeddings

                        result["emb"] = HuggingFaceEmbeddings(
                            model_name=self._settings.rag_embed_model,
                            model_kwargs={"device": "cpu"},
                        )
                    except Exception as e:  # noqa: BLE001
                        result["err"] = e

                t = threading.Thread(target=_load, daemon=True)
                t.start()
                t.join(timeout=self._settings.rag_embed_timeout)
                if t.is_alive():
                    logger.warning(
                        f"[knowledge] embedding 模型加载超时（>{self._settings.rag_embed_timeout}s），"
                        "已降级：精确哈希 + 文本相似度去重，向量检索关闭"
                    )
                    self._embed_failed = True
                    return None
                if result["err"] is not None:
                    raise result["err"]
                if result["emb"] is None:
                    self._embed_failed = True
                    return None
                self._embeddings = result["emb"]
                logger.info("[knowledge] HuggingFace embedding 就绪")
            except Exception as e:
                logger.warning(
                    f"[knowledge] embedding 不可用（{e}），"
                    "自学习退化为精确哈希 + 文本相似度去重，向量检索关闭"
                )
                self._embeddings = None
                self._embed_failed = True
        return self._embeddings

    @property
    def embedding_available(self) -> bool:
        return self._get_embeddings() is not None

    def _embed(self, texts: list[str]) -> list[list[float]] | None:
        emb = self._get_embeddings()
        if emb is None:
            return None
        try:
            vecs = emb.embed_documents(list(texts))
            return [[float(x) for x in v] for v in vecs]
        except Exception as e:
            logger.warning(f"[knowledge] 批量嵌入失败: {e}")
            return None

    def _embed_query(self, text: str) -> list[float] | None:
        emb = self._get_embeddings()
        if emb is None:
            return None
        try:
            return [float(x) for x in emb.embed_query(text)]
        except Exception as e:
            logger.warning(f"[knowledge] 查询嵌入失败: {e}")
            return None

    # ------------------------------------------------------------
    # 文本相似度兜底去重（embedding 不可用时的近似去重，防相似内容重复入库）
    # ------------------------------------------------------------
    @staticmethod
    def _normalize_text(text: str) -> str:
        """规范化文本：转小写、去空白与常见标点，用于近似比较。"""
        return re.sub(r"[\s\W_]+", "", (text or "").lower())

    def _find_similar_text(
        self, content: str, threshold: float = DEDUP_THRESHOLD
    ) -> tuple[KnowledgeItem | None, float]:
        """在库中查找与目标文本最相似的一条（SequenceMatcher 字符序列相似度）。

        无 embedding 时的降级方案：精确哈希已挡掉完全相同内容，
        这里用于拦截"换词/微调措辞"的近似重复。
        Returns:
            (最相似条目或 None, 相似度)
        """
        target = self._normalize_text(content)
        if not target:
            return None, 0.0
        best_item: KnowledgeItem | None = None
        best_ratio = 0.0
        with SessionLocal() as db:
            items = db.execute(select(KnowledgeItem)).scalars().all()
        for it in items:
            cand = self._normalize_text(it.content)
            if not cand or not target or cand == target:
                continue
            # 长度悬殊直接剪枝，避免 O(n^2) 开销
            shorter, longer = min(len(cand), len(target)), max(len(cand), len(target))
            if longer and shorter / longer < 0.5:
                continue
            ratio = SequenceMatcher(None, target, cand).ratio()
            if ratio > best_ratio:
                best_ratio = ratio
                best_item = it
        if best_item is not None and best_ratio >= threshold:
            return best_item, best_ratio
        return None, best_ratio

    # ------------------------------------------------------------
    # 向量库（内存 FAISS，从 DB 懒构建；变更后失效重建）
    # ------------------------------------------------------------
    def _ensure_store(self) -> VectorStore | None:
        """构建/复用内存向量库。无 embedding 时返回 None。"""
        if self._store is not None and self._store_valid:
            return self._store
        with self._store_lock:
            if self._store is not None and self._store_valid:
                return self._store
            self._store = VectorStore(dim=KNOWLEDGE_DIM)
            self._store_valid = True
            if not self.embedding_available:
                return None
            try:
                with SessionLocal() as db:
                    items = db.execute(
                        select(KnowledgeItem).order_by(KnowledgeItem.created_at.asc())
                    ).scalars().all()
                if items:
                    contents = [i.content for i in items]
                    vecs = self._embed(contents)
                    if vecs:
                        meta = [
                            {
                                "knowledge_id": it.id,
                                "category": it.category,
                                "title": it.title,
                            }
                            for it in items
                        ]
                        self._store.add(vecs, meta)
                        logger.info(
                            f"[knowledge] 向量库已构建: {len(items)} 条 | dim={KNOWLEDGE_DIM}"
                        )
            except Exception as e:
                logger.warning(f"[knowledge] 向量库构建失败: {e}")
                return None
        return self._store

    def _invalidate_store(self) -> None:
        """使向量库失效（任何条目增删改后调用，下次使用重建）。"""
        with self._store_lock:
            self._store_valid = False

    def _add_to_store(self, item: KnowledgeItem, vec: list[float] | None) -> None:
        """增量向向量库追加新条目（仅当库已构建且向量可用）。"""
        if vec is None or self._store is None or not self._store_valid:
            return
        try:
            self._store.add(
                [vec],
                [{"knowledge_id": item.id, "category": item.category, "title": item.title}],
            )
        except Exception as e:
            logger.warning(f"[knowledge] 向量库增量添加失败: {e}")

    # ------------------------------------------------------------
    # 自动分类（关键词加权）
    # ------------------------------------------------------------
    @staticmethod
    def auto_classify(text: str) -> str:
        """基于关键词加权打分对文本自动分类，无命中返回「未分类」。"""
        if not text:
            return DEFAULT_CATEGORY
        lower = text.lower()
        best_category = DEFAULT_CATEGORY
        best_score = 0
        for category, keywords in CATEGORY_KEYWORDS.items():
            score = sum(1 for kw in keywords if kw in lower)
            if score > best_score:
                best_score = score
                best_category = category
        return best_category

    # ------------------------------------------------------------
    # 自学习入库（核心：自动分类 + 双重去重）
    # ------------------------------------------------------------
    def learn(
        self,
        content: str,
        title: str = "",
        category: str | None = None,
        source: str = "learned",
        source_ref: str | None = None,
    ) -> dict[str, Any]:
        """将一段内容自学习入库。

        流程：
        1. 空内容直接跳过
        2. 精确去重（SHA-256 指纹）
        3. 相似去重（向量余弦相似度 >= 阈值）
        4. 未指定分类则自动分类
        5. 入库并增量更新向量库

        Returns:
            {added, reason, category, item_id, score, total, detail}
        """
        content = (content or "").strip()
        if not content:
            return {
                "added": False, "reason": "empty", "category": DEFAULT_CATEGORY,
                "item_id": None, "score": None, "total": self.count(), "detail": "内容为空，跳过",
            }

        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()

        # 1. 精确去重
        with SessionLocal() as db:
            dup = db.execute(
                select(KnowledgeItem).where(KnowledgeItem.content_hash == digest)
            ).scalar_one_or_none()
            if dup is not None:
                return {
                    "added": False, "reason": "exact_duplicate",
                    "category": dup.category, "item_id": dup.id, "score": 1.0,
                    "total": self.count(), "detail": "内容已存在（精确匹配），跳过重复入库",
                }

        # 2. 相似去重（向量可用时用向量相似度；否则用文本相似度兜底）
        vec = None
        if self.embedding_available:
            vecs = self._embed([content])
            if vecs:
                vec = vecs[0]
                store = self._ensure_store()
                if store is not None and store.size > 0:
                    hits = store.search(vec, top_k=1, min_score=DEDUP_THRESHOLD)
                    if hits:
                        hit = hits[0]
                        return {
                            "added": False, "reason": "similar_duplicate",
                            "category": (hit.get("metadata") or {}).get("category", DEFAULT_CATEGORY),
                            "item_id": (hit.get("metadata") or {}).get("knowledge_id"),
                            "score": round(hit["score"], 4),
                            "total": self.count(),
                            "detail": f"内容与库中条目相似度过高（{hit['score']:.2f} >= {DEDUP_THRESHOLD}），跳过入库",
                        }
        else:
            # embedding 不可用：文本相似度近似去重
            dup_item, dup_ratio = self._find_similar_text(content)
            if dup_item is not None:
                return {
                    "added": False, "reason": "similar_duplicate",
                    "category": dup_item.category, "item_id": dup_item.id,
                    "score": round(dup_ratio, 4),
                    "total": self.count(),
                    "detail": f"内容与库中条目相似度过高（{dup_ratio:.2f} >= {DEDUP_THRESHOLD}），跳过入库",
                }

        # 3. 自动分类
        final_category = (category or "").strip() or self.auto_classify(content)

        # 4. 入库
        item = KnowledgeItem(
            category=final_category,
            title=(title or "").strip()[:512],
            content=content,
            source=source if source in ("learned", "manual") else "learned",
            source_ref=(source_ref or None),
            content_hash=digest,
        )
        with SessionLocal() as db:
            db.add(item)
            db.commit()
            db.refresh(item)

        # 5. 增量更新向量库
        self._add_to_store(item, vec)

        logger.info(
            f"[knowledge] 自学习入库: id={item.id} | 分类={final_category} | "
            f"来源={item.source} | 内容长度={len(content)}"
        )
        return {
            "added": True, "reason": "added", "category": final_category,
            "item_id": item.id, "score": None,
            "total": self.count(), "detail": "已自动分类并入库",
        }

    # ------------------------------------------------------------
    # 向量检索
    # ------------------------------------------------------------
    def search(self, query: str, k: int = 5, min_score: float = 0.0) -> list[dict[str, Any]]:
        """基于向量相似度检索知识库。

        Returns:
            [{id, category, title, content, source, score}]，按分数降序；
            无 embedding 或库为空时返回空列表
        """
        vec = self._embed_query(query)
        store = self._ensure_store()
        if vec is None or store is None or store.size == 0:
            return []
        hits = store.search(vec, top_k=k, min_score=min_score)
        if not hits:
            return []

        results: list[dict[str, Any]] = []
        with SessionLocal() as db:
            for hit in hits:
                kid = (hit.get("metadata") or {}).get("knowledge_id")
                item = db.get(KnowledgeItem, kid) if kid else None
                if item is None:
                    continue
                results.append(
                    {
                        "id": item.id,
                        "category": item.category,
                        "title": item.title,
                        "content": item.content,
                        "source": item.source,
                        "source_ref": item.source_ref,
                        "score": round(hit["score"], 4),
                    }
                )
        results.sort(key=lambda r: r["score"], reverse=True)
        return results

    # ------------------------------------------------------------
    # CRUD（管理员）
    # ------------------------------------------------------------
    def list_items(
        self,
        category: str | None = None,
        keyword: str | None = None,
        page: int = 1,
        size: int = 20,
    ) -> dict[str, Any]:
        """分页查询知识库条目（支持分类过滤与关键词搜索）。"""
        with SessionLocal() as db:
            stmt = select(KnowledgeItem)
            if category:
                stmt = stmt.where(KnowledgeItem.category == category)
            if keyword:
                kw = f"%{keyword}%"
                stmt = stmt.where(
                    or_(
                        KnowledgeItem.title.like(kw),
                        KnowledgeItem.content.like(kw),
                    )
                )
            total = db.execute(
                select(func.count()).select_from(stmt.subquery())
            ).scalar_one()
            page = max(1, page)
            size = min(max(1, size), 100)
            rows = (
                db.execute(
                    stmt.order_by(
                        KnowledgeItem.updated_at.desc(),
                        KnowledgeItem.created_at.desc(),
                    )
                    .offset((page - 1) * size)
                    .limit(size)
                )
                .scalars()
                .all()
            )
            return {"items": rows, "total": total, "page": page, "size": size}

    def get_item(self, item_id: str) -> KnowledgeItem | None:
        with SessionLocal() as db:
            return db.get(KnowledgeItem, item_id)

    def create_item(
        self,
        content: str,
        title: str = "",
        category: str | None = None,
        source_ref: str | None = None,
    ) -> dict[str, Any]:
        """管理员手工新建条目（同样执行去重，防止重复入库）。"""
        content = (content or "").strip()
        if not content:
            raise ValueError("内容不能为空")
        final_category = (category or "").strip() or self.auto_classify(content)
        item = KnowledgeItem(
            category=final_category,
            title=(title or "").strip()[:512],
            content=content,
            source="manual",
            source_ref=source_ref or None,
            content_hash=hashlib.sha256(content.encode("utf-8")).hexdigest(),
        )
        with SessionLocal() as db:
            # 精确去重
            dup = db.execute(
                select(KnowledgeItem).where(
                    KnowledgeItem.content_hash == item.content_hash
                )
            ).scalar_one_or_none()
            if dup is not None:
                raise ValueError("该内容已存在于知识库中，请勿重复添加")
            # 相似去重（向量可用时用向量相似度；否则用文本相似度兜底）
            if self.embedding_available:
                vecs = self._embed([content])
                store = self._ensure_store()
                if vecs and store is not None and store.size > 0:
                    hits = store.search(vecs[0], top_k=1, min_score=DEDUP_THRESHOLD)
                    if hits:
                        raise ValueError(
                            f"内容与库中条目相似度过高（{hits[0]['score']:.2f}），请勿重复添加"
                        )
            else:
                dup_item, dup_ratio = self._find_similar_text(content)
                if dup_item is not None:
                    raise ValueError(
                        f"内容与库中条目相似度过高（{dup_ratio:.2f}），请勿重复添加"
                    )
            db.add(item)
            db.commit()
            db.refresh(item)
            self._add_to_store(item, vecs[0] if (self.embedding_available and vecs) else None)
            return {
                "added": True, "item_id": item.id, "category": item.category,
                "detail": "知识条目已创建",
            }

    def update_item(
        self,
        item_id: str,
        category: str | None = None,
        title: str | None = None,
        content: str | None = None,
        source_ref: str | None = None,
    ) -> KnowledgeItem | None:
        """更新知识条目（内容变更时重算指纹与分类）。"""
        with SessionLocal() as db:
            item = db.get(KnowledgeItem, item_id)
            if item is None:
                return None
            if category is not None and category.strip():
                item.category = category.strip()
            if title is not None:
                item.title = title.strip()[:512]
            if source_ref is not None:
                item.source_ref = source_ref.strip() or None
            if content is not None and content.strip():
                new_content = content.strip()
                item.content = new_content
                item.content_hash = hashlib.sha256(new_content.encode("utf-8")).hexdigest()
                # 内容变更后重新自动分类（若未手动指定新分类）
                if not (category and category.strip()):
                    item.category = self.auto_classify(new_content)
            db.add(item)
            db.commit()
            db.refresh(item)
            self._invalidate_store()
            return item

    def delete_item(self, item_id: str) -> bool:
        with SessionLocal() as db:
            item = db.get(KnowledgeItem, item_id)
            if item is None:
                return False
            db.delete(item)
            db.commit()
            self._invalidate_store()
            return True

    # ------------------------------------------------------------
    # 统计
    # ------------------------------------------------------------
    def count(self) -> int:
        with SessionLocal() as db:
            return db.query(KnowledgeItem).count()

    def stats(self) -> list[dict[str, Any]]:
        """按分类统计条目数。"""
        with SessionLocal() as db:
            rows = db.execute(
                select(KnowledgeItem.category, func.count())
                .group_by(KnowledgeItem.category)
                .order_by(func.count().desc())
            ).all()
            return [{"category": c, "count": n} for c, n in rows]

    def categories(self) -> list[str]:
        """全部已使用的分类（用于下拉筛选）。"""
        with SessionLocal() as db:
            rows = db.execute(
                select(KnowledgeItem.category)
                .distinct()
                .order_by(KnowledgeItem.category)
            ).scalars().all()
            return list(rows)


# ===== 单例 =====
_knowledge_service: KnowledgeService | None = None
_knowledge_lock = threading.Lock()


def get_knowledge_service() -> KnowledgeService:
    """获取全局知识库服务单例。"""
    global _knowledge_service
    with _knowledge_lock:
        if _knowledge_service is None:
            _knowledge_service = KnowledgeService()
        return _knowledge_service


def reset_knowledge_service() -> KnowledgeService:
    """重置知识库服务（配置变更后调用）。"""
    global _knowledge_service
    with _knowledge_lock:
        _knowledge_service = KnowledgeService()
    return _knowledge_service
