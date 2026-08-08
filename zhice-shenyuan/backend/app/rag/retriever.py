"""检索接口。

将 embedder + vector_store + 数据库整合，
提供高级检索功能：
- 根据研究问题检索相关文献片段
- 返回带元数据的结果（来源文件、章节、相似度分数）
- 支持按文件类型过滤
"""

from dataclasses import dataclass, field
from typing import Any

from loguru import logger
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import DocumentChunk, FileRecord
from app.rag.chunker import chunk_parsed_file, ChunkResult
from app.rag.embedder import get_embedder
from app.rag.vector_store import get_vector_store, get_index_path


@dataclass
class RetrievalResult:
    """单条检索结果。"""

    chunk_id: str | None
    file_id: str | None
    filename: str
    section: str
    content: str
    score: float
    metadata: dict[str, Any] = field(default_factory=dict)


class Retriever:
    """高级检索器。"""

    def __init__(self) -> None:
        self.embedder = get_embedder()
        self.store = get_vector_store()

    async def index_file(
        self,
        file_record: FileRecord,
        parsed: dict[str, Any],
        db: Session,
    ) -> int:
        """将文件解析结果分块、向量化并加入索引。

        Args:
            file_record: 文件记录
            parsed: 解析结果
            db: 数据库会话

        Returns:
            添加的向量数量
        """
        # 分块
        chunks = chunk_parsed_file(
            file_id=file_record.id,
            filename=file_record.filename,
            file_type=file_record.file_type,
            parsed=parsed,
        )
        if not chunks:
            logger.warning(f"文件 {file_record.filename} 无可索引分块")
            return 0

        # 向量化
        texts = [c.content for c in chunks]
        vectors = await self.embedder.embed_batch(texts)

        # 添加到向量索引
        metadata_list = [
            {
                "file_id": file_record.id,
                "filename": file_record.filename,
                "section": c.section,
                "chunk_index": c.chunk_index,
                **c.metadata,
            }
            for c in chunks
        ]
        ids = self.store.add(vectors, metadata_list)

        # 保存 DocumentChunk 到数据库
        for chunk, vec_id in zip(chunks, ids):
            doc_chunk = DocumentChunk(
                file_id=file_record.id,
                chunk_index=chunk.chunk_index,
                section=chunk.section,
                content=chunk.content,
                faiss_idx=vec_id,
            )
            db.add(doc_chunk)

        db.commit()
        logger.info(
            f"文件 {file_record.filename} 索引完成: {len(chunks)} 块, "
            f"向量索引位置 {ids[0]}-{ids[-1]}"
        )
        return len(chunks)

    async def retrieve(
        self,
        query: str,
        top_k: int = 5,
        min_score: float = 0.1,
        db: Session | None = None,
    ) -> list[RetrievalResult]:
        """检索与查询相关的文本块。

        Args:
            query: 研究问题或查询文本
            top_k: 返回前 K 条结果
            min_score: 最小相似度阈值
            db: 数据库会话（可选，用于加载完整块内容）

        Returns:
            检索结果列表
        """
        # 生成查询向量
        query_vec = await self.embedder.embed(query)

        # 向量搜索
        hits = self.store.search(query_vec, top_k=top_k, min_score=min_score)
        if not hits:
            logger.debug(f"检索无结果: query={query[:50]}")
            return []

        results: list[RetrievalResult] = []

        # 如果有数据库会话，加载完整块内容
        if db is not None:
            for hit in hits:
                meta = hit.get("metadata", {})
                faiss_idx = hit.get("id")
                # 尝试从数据库加载完整块
                stmt = select(DocumentChunk).where(
                    DocumentChunk.faiss_idx == faiss_idx
                )
                chunk = db.execute(stmt).scalar_one_or_none()
                if chunk:
                    results.append(
                        RetrievalResult(
                            chunk_id=chunk.id,
                            file_id=chunk.file_id,
                            filename=meta.get("filename", ""),
                            section=chunk.section or "",
                            content=chunk.content,
                            score=hit["score"],
                            metadata=meta,
                        )
                    )
                else:
                    results.append(self._hit_to_result(hit))
        else:
            for hit in hits:
                results.append(self._hit_to_result(hit))

        logger.info(f"检索完成: query={query[:50]}... | 结果数={len(results)}")
        return results

    def _hit_to_result(self, hit: dict[str, Any]) -> RetrievalResult:
        """将向量搜索结果转为 RetrievalResult。"""
        meta = hit.get("metadata", {})
        return RetrievalResult(
            chunk_id=None,
            file_id=meta.get("file_id"),
            filename=meta.get("filename", ""),
            section=meta.get("section", ""),
            content=meta.get("content", ""),
            score=hit.get("score", 0.0),
            metadata=meta,
        )

    def persist(self) -> None:
        """持久化索引到磁盘。"""
        self.store.persist(get_index_path())
        logger.info("[retriever] 索引已持久化")

    def load(self) -> None:
        """从磁盘加载索引。"""
        self.store.load(get_index_path())
        logger.info(f"[retriever] 索引已加载, size={self.store.size}")

    def clear(self) -> None:
        """清空索引。"""
        self.store.clear()
        logger.info("[retriever] 索引已清空")


# ===== 单例 =====
_retriever: Retriever | None = None


def get_retriever() -> Retriever:
    """获取全局 Retriever 单例。"""
    global _retriever
    if _retriever is None:
        _retriever = Retriever()
    return _retriever
