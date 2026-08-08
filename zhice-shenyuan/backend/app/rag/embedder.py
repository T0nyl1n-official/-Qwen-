"""向量生成模块。

支持两种模式：
- USE_MOCK_LLM=true：基于 hash 的确定性伪向量（离线开发用）
- USE_MOCK_LLM=false：通过 DashScope text-embedding-v2 生成真实向量
"""

import hashlib
import struct
from typing import Any

import httpx
from loguru import logger

from app.config import get_settings


# Mock 向量维度（与 DashScope text-embedding-v2 对齐：1536）
MOCK_DIM = 1536
# 真实向量维度
REAL_DIM = 1536


class Embedder:
    """向量生成器。"""

    def __init__(self, use_mock: bool | None = None) -> None:
        settings = get_settings()
        self.use_mock = use_mock if use_mock is not None else settings.use_mock_llm
        self.model = settings.qwen_embed_model
        self.api_key = settings.dashscope_api_key
        self.timeout = settings.qwen_timeout
        self.max_retries = settings.qwen_max_retries
        self.dim = MOCK_DIM if self.use_mock else REAL_DIM

    async def embed(self, text: str) -> list[float]:
        """生成单条文本的向量。

        Args:
            text: 输入文本

        Returns:
            向量（float 列表）
        """
        if not text or not text.strip():
            return [0.0] * self.dim

        if self.use_mock:
            return self._mock_embed(text)
        return await self._real_embed(text)

    async def embed_batch(self, texts: list[str]) -> list[list[float]]:
        """批量生成向量。

        Args:
            texts: 文本列表

        Returns:
            向量列表
        """
        if not texts:
            return []

        if self.use_mock:
            return [self._mock_embed(t) for t in texts]
        return await self._real_embed_batch(texts)

    def _mock_embed(self, text: str) -> list[float]:
        """基于 hash 的确定性伪向量。

        同一段文本始终生成相同向量，便于离线测试检索功能。
        """
        # 使用 SHA-256 生成确定性种子
        h = hashlib.sha256(text.encode("utf-8")).digest()
        # 用 hash 值填充向量
        vec = []
        for i in range(self.dim):
            # 循环使用 hash 字节
            byte_idx = i % len(h)
            # 将字节映射到 [-1, 1] 区间
            val = (h[byte_idx] / 127.5) - 1.0
            vec.append(val)
        # L2 归一化
        norm = sum(v * v for v in vec) ** 0.5
        if norm > 0:
            vec = [v / norm for v in vec]
        return vec

    async def _real_embed(self, text: str) -> list[float]:
        """通过 DashScope API 生成真实向量。"""
        results = await self._real_embed_batch([text])
        return results[0] if results else [0.0] * self.dim

    async def _real_embed_batch(self, texts: list[str]) -> list[list[float]]:
        """批量调用 DashScope embedding API。"""
        url = "https://dashscope.aliyuncs.com/api/v1/services/embeddings/text-embedding/text-embedding"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": self.model,
            "input": {"texts": texts},
        }

        for attempt in range(self.max_retries):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    resp = await client.post(url, json=payload, headers=headers)
                    resp.raise_for_status()
                    data = resp.json()

                embeddings = data.get("output", {}).get("embeddings", [])
                vectors = [e.get("embedding", []) for e in embeddings]
                logger.debug(f"DashScope embedding 成功: {len(vectors)} 条, dim={len(vectors[0]) if vectors else 0}")
                return vectors

            except Exception as e:
                logger.warning(
                    f"DashScope embedding 调用失败 (attempt {attempt + 1}/{self.max_retries}): {e}"
                )
                if attempt < self.max_retries - 1:
                    import asyncio
                    await asyncio.sleep(2 ** attempt)
                else:
                    # 最终失败，回退到 mock
                    logger.error("DashScope embedding 全部失败，回退到 mock 向量")
                    return [self._mock_embed(t) for t in texts]

        return [self._mock_embed(t) for t in texts]


# ===== 单例 =====
_embedder: Embedder | None = None


def get_embedder() -> Embedder:
    """获取全局 Embedder 单例。"""
    global _embedder
    if _embedder is None:
        _embedder = Embedder()
    return _embedder
