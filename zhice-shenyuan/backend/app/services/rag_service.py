"""LangChain RAG 知识库问答服务。

基于 Qwen_main/rag/rag_tool.py 的 GeologyRAGTool 移植，适配现有系统架构。

能力：
- 从本地 FAISS 索引检索地质文献片段（HuggingFace 本地 embedding BAAI/bge-small-zh-v1.5）
- 调用 Qwen（ChatTongyi）基于检索片段生成专业解答

设计要点：
- 懒加载：首次调用时才初始化 FAISS + embedding 模型，避免启动阻塞
- 无索引降级：FAISS 索引不存在时返回空结果并记录警告，不阻断任务流程
- 异步接口：LangChain chain.invoke 是同步的，用 asyncio.to_thread 包装为异步
- 单例模式：get_rag_service() 全局复用，reset_rag_service() 配置变更后重建
"""

import asyncio
import os
from typing import Any

from loguru import logger

from app.config import get_settings


class RAGService:
    """LangChain RAG 知识库服务（单例）。

    封装 FAISS 向量检索 + Qwen 生成，提供两条接口：
    - retrieve(): 检索相关文献片段（返回原文 + 分数）
    - query(): 检索 + Qwen 生成完整解答
    """

    def __init__(self) -> None:
        self._settings = get_settings()
        # 防断网：HuggingFace 镜像
        os.environ["HF_ENDPOINT"] = self._settings.hf_endpoint
        os.environ.setdefault("OMP_NUM_THREADS", "1")

        # 懒加载标记
        self._initialized = False
        self._available = False
        self._vectordb: Any = None  # FAISS 实例
        self._retriever: Any = None  # LangChain retriever
        self._chain: Any = None  # LCEL RAG chain
        self._embeddings: Any = None  # HuggingFaceEmbeddings

    @property
    def is_available(self) -> bool:
        """知识库是否可用（索引已加载）。"""
        return self._available

    def _ensure_initialized(self) -> None:
        """懒加载初始化 FAISS 索引 + embedding + LCEL chain。

        无索引时设置 _available=False 并返回，不抛异常。
        """
        if self._initialized:
            return
        self._initialized = True

        if not self._settings.rag_enabled:
            logger.debug("[rag] RAG_ENABLED=false，知识库问答禁用")
            return

        index_path = self._settings.rag_faiss_abs
        # FAISS 保存为 index_path/payload 或 index_path + .faiss 等，langchain load_local 需目录存在
        if not index_path.exists():
            logger.warning(
                f"[rag] FAISS 索引目录不存在: {index_path}，"
                "请先运行 python -m scripts.build_rag_db 构建知识库"
            )
            return

        try:
            from langchain_huggingface import HuggingFaceEmbeddings
            from langchain_community.vectorstores import FAISS

            logger.info(
                f"[rag] 正在加载 FAISS 索引: {index_path} | "
                f"embedding={self._settings.rag_embed_model}"
            )
            self._embeddings = HuggingFaceEmbeddings(
                model_name=self._settings.rag_embed_model,
                model_kwargs={"device": "cpu"},
            )
            self._vectordb = FAISS.load_local(
                str(index_path),
                self._embeddings,
                allow_dangerous_deserialization=True,
            )
            self._retriever = self._vectordb.as_retriever(
                search_kwargs={"k": self._settings.rag_top_k}
            )
            self._chain = self._build_chain()
            self._available = True
            logger.info("[rag] 知识库加载完成，RAG 问答就绪")
        except ImportError as e:
            logger.warning(
                f"[rag] LangChain 依赖未安装，RAG 不可用: {e}。"
                "请 pip install langchain-huggingface langchain-community"
            )
        except Exception as e:
            logger.warning(f"[rag] 知识库加载失败，RAG 不可用: {e}")

    def _build_chain(self) -> Any:
        """构建 LCEL RAG chain（检索 → 格式化 → prompt → Qwen → 输出）。"""
        from langchain_community.chat_models import ChatTongyi
        from langchain_core.prompts import ChatPromptTemplate
        from langchain_core.runnables import RunnablePassthrough
        from langchain_core.output_parsers import StrOutputParser

        # 设置 DashScope API Key（ChatTongyi 读取环境变量）
        os.environ["DASHSCOPE_API_KEY"] = self._settings.dashscope_api_key

        llm = ChatTongyi(
            model=self._settings.qwen_model,
            temperature=0.1,
        )

        prompt = ChatPromptTemplate.from_template(
            """你是一位资深的油气勘探与地质学专家。
请你严格基于以下提供的【文献参考资料】来回答问题。
如果文献中没有相关信息，请明确回答"根据当前文献资料，证据不足"。禁止凭空捏造。

【文献参考资料】：
{context}

【用户提问】：
{question}

请给出结构清晰、专业严谨的解答："""
        )

        def format_docs(docs: list) -> str:
            return "\n\n".join(d.page_content for d in docs)

        return (
            {"context": self._retriever | format_docs, "question": RunnablePassthrough()}
            | prompt
            | llm
            | StrOutputParser()
        )

    async def retrieve(self, question: str, k: int | None = None) -> list[dict[str, Any]]:
        """检索与问题相关的文献片段（FAISS 语料 + 知识库自学习条目合并）。

        Args:
            question: 查询问题
            k: 返回条数（None 时用配置 rag_top_k）

        Returns:
            检索结果列表，每条含 content/score/metadata；
            知识库不可用时返回空列表

        自学习能力：检索完成后，将命中片段后台送入知识库服务自动分类入库
        （带精确 + 相似双重去重，重复内容不会再次入库）。
        """
        self._ensure_initialized()
        k = k or self._settings.rag_top_k
        results: list[dict[str, Any]] = []

        # 1. FAISS 语料检索（LangChain RAG，可用时）
        if self._available:
            try:
                search_kwargs = {"k": k}
                docs = await asyncio.to_thread(
                    self._retriever.invoke, question, search_kwargs
                )
                for i, doc in enumerate(docs):
                    results.append(
                        {
                            "content": doc.page_content,
                            "score": float(getattr(doc, "_score", 0.0)) if hasattr(doc, "_score") else 0.0,
                            "metadata": dict(doc.metadata) if doc.metadata else {},
                            "rank": i + 1,
                        }
                    )
            except Exception as e:
                logger.warning(f"[rag] FAISS 检索失败: {e}")

        # 2. 知识库（自学习条目 + 管理员维护条目）向量检索，合并结果
        try:
            from app.services.knowledge_service import get_knowledge_service

            kb_docs = await asyncio.to_thread(
                get_knowledge_service().search, question, k
            )
            seen = {r["content"][:200] for r in results}
            for kb in kb_docs:
                if kb["content"][:200] in seen:
                    continue
                seen.add(kb["content"][:200])
                results.append(
                    {
                        "content": kb["content"],
                        "score": float(kb["score"]),
                        "metadata": {
                            "source": kb.get("source_ref") or kb.get("title") or "知识库",
                            "knowledge_id": kb["id"],
                            "category": kb["category"],
                            "source": "knowledge_base",
                        },
                        "rank": 0,
                    }
                )
        except Exception as e:
            logger.debug(f"[rag] 知识库检索合并失败: {e}")

        # 3. 重排（FAISS 分数与知识库分数统一按相似度降序）
        results.sort(key=lambda r: r.get("score", 0.0), reverse=True)
        for i, r in enumerate(results):
            r["rank"] = i + 1
        top = results[:k]

        # 4. 自学习：将本次命中片段后台自动分类入库（去重由知识库服务保证）
        if top:
            try:
                task = asyncio.create_task(self._learn_in_background(top))
                # 避免任务引用被 GC 回收
                self._learning_tasks: set = getattr(self, "_learning_tasks", set())
                self._learning_tasks.add(task)
                task.add_done_callback(self._learning_tasks.discard)
            except Exception as e:
                logger.debug(f"[rag] 触发自学习失败: {e}")

        logger.info(f"[rag] 检索完成: query={question[:50]}... | 结果数={len(top)}")
        return top

    async def _learn_in_background(self, docs: list[dict[str, Any]]) -> None:
        """将检索到的片段送入知识库自学习（后台执行，不阻塞检索响应）。"""
        try:
            from app.services.knowledge_service import get_knowledge_service

            service = get_knowledge_service()
            for doc in docs:
                meta = doc.get("metadata") or {}
                source_ref = (
                    meta.get("source")
                    or meta.get("filename")
                    or meta.get("title")
                    or ""
                )
                source_ref = str(source_ref) if source_ref else None
                await asyncio.to_thread(
                    service.learn,
                    doc.get("content", ""),
                    title=source_ref or "",
                    source="learned",
                    source_ref=source_ref,
                )
            logger.info(f"[rag] 自学习完成: 处理 {len(docs)} 个检索片段")
        except Exception as e:
            logger.debug(f"[rag] 自学习后台任务失败: {e}")

    async def query(self, question: str) -> str:
        """基于知识库生成完整解答（检索 + Qwen）。

        Args:
            question: 查询问题

        Returns:
            Qwen 基于文献生成的解答文本；
            知识库不可用时返回空字符串
        """
        self._ensure_initialized()
        if not self._available:
            return ""

        try:
            response = await asyncio.to_thread(self._chain.invoke, question)
            logger.info(f"[rag] 问答完成: query={question[:50]}...")
            return response
        except Exception as e:
            logger.warning(f"[rag] 问答失败: {e}")
            return ""

    def close(self) -> None:
        """释放资源（重置单例时调用）。"""
        self._vectordb = None
        self._retriever = None
        self._chain = None
        self._embeddings = None
        self._initialized = False
        self._available = False


# ===== 单例 =====
_rag_service: RAGService | None = None


def get_rag_service() -> RAGService:
    """获取全局 RAG 服务单例。"""
    global _rag_service
    if _rag_service is None:
        _rag_service = RAGService()
    return _rag_service


def reset_rag_service() -> RAGService:
    """强制重新初始化 RAG 服务。

    在设置面板切换 RAG_ENABLED 或修改知识库路径后调用。
    """
    global _rag_service
    if _rag_service is not None:
        _rag_service.close()
    _rag_service = RAGService()
    logger.info("[rag] RAGService 已重置")
    return _rag_service
