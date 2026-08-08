"""FAISS 向量索引管理。

提供向量存储、检索和持久化功能。
当 FAISS 不可用时，回退到内存中的暴力搜索。
"""

import json
import os
from pathlib import Path
from typing import Any

import numpy as np
from loguru import logger

from app.config import get_settings


class VectorStore:
    """向量存储与检索。

    使用 FAISS 管理向量索引，支持：
    - add: 添加向量与元数据
    - search: 余弦相似度搜索 top-k
    - persist: 保存索引到磁盘
    - load: 从磁盘加载索引
    """

    def __init__(self, dim: int = 1536) -> None:
        self.dim = dim
        self._index: Any = None  # faiss.Index 或 None
        self._vectors: list[list[float]] = []  # 回退存储
        self._metadata: list[dict[str, Any]] = []  # 每个向量的元数据
        self._init_index()

    def _init_index(self) -> None:
        """初始化 FAISS 索引（或回退到内存模式）。"""
        try:
            import faiss

            # 使用 L2 归一化 + Inner Product = 余弦相似度
            self._index = faiss.IndexFlatIP(self.dim)
            logger.info(f"[vector_store] FAISS 索引初始化成功, dim={self.dim}")
        except ImportError:
            logger.warning("[vector_store] FAISS 未安装，使用内存暴力搜索回退")
            self._index = None

    @property
    def size(self) -> int:
        """当前索引中的向量数量。"""
        if self._index is not None:
            return self._index.ntotal
        return len(self._vectors)

    def add(
        self,
        vectors: list[list[float]],
        metadata: list[dict[str, Any]] | None = None,
    ) -> list[int]:
        """添加向量到索引。

        Args:
            vectors: 向量列表
            metadata: 每个向量的元数据

        Returns:
            每个向量在索引中的位置 ID 列表
        """
        if not vectors:
            return []

        if metadata is None:
            metadata = [{} for _ in vectors]

        ids: list[int] = []
        if self._index is not None:
            import faiss

            arr = np.array(vectors, dtype=np.float32)
            # L2 归一化（使 Inner Product = 余弦相似度）
            faiss.normalize_L2(arr)
            self._index.add(arr)
            base = len(self._metadata)
            for i, meta in enumerate(metadata):
                self._metadata.append(meta)
                ids.append(base + i)
        else:
            # 内存回退
            base = len(self._vectors)
            for i, (vec, meta) in enumerate(zip(vectors, metadata)):
                self._vectors.append(vec)
                self._metadata.append(meta)
                ids.append(base + i)

        logger.debug(f"[vector_store] 添加 {len(vectors)} 条向量, 总计 {self.size}")
        return ids

    def search(
        self,
        query_vec: list[float],
        top_k: int = 5,
        min_score: float = 0.0,
    ) -> list[dict[str, Any]]:
        """搜索最相似的向量。

        Args:
            query_vec: 查询向量
            top_k: 返回前 K 条结果
            min_score: 最小相似度阈值

        Returns:
            搜索结果列表 [{id, score, metadata}]
        """
        if self.size == 0:
            return []

        k = min(top_k, self.size)

        if self._index is not None:
            import faiss

            arr = np.array([query_vec], dtype=np.float32)
            faiss.normalize_L2(arr)
            scores, indices = self._index.search(arr, k)

            results = []
            for score, idx in zip(scores[0], indices[0]):
                if idx < 0 or score < min_score:
                    continue
                results.append({
                    "id": int(idx),
                    "score": float(score),
                    "metadata": self._metadata[idx] if idx < len(self._metadata) else {},
                })
            return results
        else:
            # 内存暴力搜索
            query_arr = np.array(query_vec, dtype=np.float32)
            norm = np.linalg.norm(query_arr)
            if norm > 0:
                query_arr = query_arr / norm

            scored: list[tuple[float, int]] = []
            for i, vec in enumerate(self._vectors):
                vec_arr = np.array(vec, dtype=np.float32)
                v_norm = np.linalg.norm(vec_arr)
                if v_norm > 0:
                    vec_arr = vec_arr / v_norm
                score = float(np.dot(query_arr, vec_arr))
                if score >= min_score:
                    scored.append((score, i))

            scored.sort(key=lambda x: x[0], reverse=True)
            results = []
            for score, idx in scored[:k]:
                results.append({
                    "id": idx,
                    "score": score,
                    "metadata": self._metadata[idx] if idx < len(self._metadata) else {},
                })
            return results

    def persist(self, path: str | Path) -> None:
        """保存索引到磁盘。

        Args:
            path: 保存路径（不含扩展名）
        """
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)

        # 保存元数据（JSON）
        meta_path = path.with_suffix(".meta.json")
        meta_path.write_text(
            json.dumps(
                {"dim": self.dim, "metadata": self._metadata},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        # 保存向量索引
        if self._index is not None:
            import faiss

            faiss_path = path.with_suffix(".faiss")
            faiss.write_index(self._index, str(faiss_path))
            logger.info(f"[vector_store] FAISS 索引保存到 {faiss_path}")
        else:
            # 内存模式保存向量
            vec_path = path.with_suffix(".vectors.json")
            vec_path.write_text(
                json.dumps(self._vectors, ensure_ascii=False),
                encoding="utf-8",
            )
            logger.info(f"[vector_store] 向量保存到 {vec_path}")

    def load(self, path: str | Path) -> None:
        """从磁盘加载索引。

        Args:
            path: 加载路径（不含扩展名）
        """
        path = Path(path)

        # 加载元数据
        meta_path = path.with_suffix(".meta.json")
        if not meta_path.exists():
            logger.warning(f"[vector_store] 元数据文件不存在: {meta_path}")
            return

        meta_data = json.loads(meta_path.read_text(encoding="utf-8"))
        self.dim = meta_data.get("dim", self.dim)
        self._metadata = meta_data.get("metadata", [])
        self._init_index()

        # 加载向量索引
        if self._index is not None:
            import faiss

            faiss_path = path.with_suffix(".faiss")
            if faiss_path.exists():
                self._index = faiss.read_index(str(faiss_path))
                logger.info(f"[vector_store] FAISS 索引加载自 {faiss_path}, ntotal={self._index.ntotal}")
        else:
            vec_path = path.with_suffix(".vectors.json")
            if vec_path.exists():
                self._vectors = json.loads(vec_path.read_text(encoding="utf-8"))
                logger.info(f"[vector_store] 向量加载自 {vec_path}, count={len(self._vectors)}")

    def clear(self) -> None:
        """清空索引。"""
        self._init_index()
        self._vectors = []
        self._metadata = []
        logger.info("[vector_store] 索引已清空")


# ===== 单例 =====
_vector_store: VectorStore | None = None


def get_vector_store() -> VectorStore:
    """获取全局 VectorStore 单例。"""
    global _vector_store
    if _vector_store is None:
        settings = get_settings()
        dim = 1536  # 与 embedder 对齐
        _vector_store = VectorStore(dim=dim)
    return _vector_store


def get_index_path() -> Path:
    """获取 FAISS 索引持久化路径。"""
    settings = get_settings()
    return settings.parsed_abs / "faiss_index"
