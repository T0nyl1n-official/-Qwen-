"""RAG 检索增强生成模块。

包含：
- terminology：油气勘探术语表
- chunker：文档分块策略
- embedder：向量生成（DashScope / Mock）
- vector_store：FAISS 索引管理
- retriever：检索接口
- citation_checker：引用校验（禁止虚构引用）
"""

from app.rag.terminology import TERMINOLOGY, get_terms_by_category, extract_terms
from app.rag.chunker import chunk_parsed_file, ChunkResult
from app.rag.embedder import get_embedder, Embedder
from app.rag.vector_store import get_vector_store, VectorStore
from app.rag.retriever import get_retriever, RetrievalResult
from app.rag.citation_checker import check_citations, CitationCheckResult

__all__ = [
    "TERMINOLOGY",
    "get_terms_by_category",
    "extract_terms",
    "chunk_parsed_file",
    "ChunkResult",
    "get_embedder",
    "Embedder",
    "get_vector_store",
    "VectorStore",
    "get_retriever",
    "RetrievalResult",
    "check_citations",
    "CitationCheckResult",
]
