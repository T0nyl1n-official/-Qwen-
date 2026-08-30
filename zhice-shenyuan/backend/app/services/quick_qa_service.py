"""快速模式问答 与 专家模式任务追问 服务。

核心能力：
1. 快速模式（类豆包问答）：
   - 复用同一套 RAG 知识库检索增强（get_rag_service）
   - 对话记忆：近期消息保留原文作为上下文（滑动窗口）
   - 上下文压缩：早期对话通过 Qwen 折叠为摘要（summary），
     既保留"前文记忆"又避免上下文无限膨胀
2. 专家模式任务追问：
   - 基于已完成任务的研究背景（研究问题/方向/最新假设/证据链）
   - 结合 RAG 检索增强，支持依据当前研究进行连续追问
"""

from __future__ import annotations

from typing import Any

from loguru import logger
from sqlalchemy import select

from app.models.db import SessionLocal
from app.models.tables import (
    Evidence,
    Hypothesis,
    QuickMessage,
    QuickSession,
    Task,
    TaskFollowup,
)
from app.services.qwen_client import get_qwen_client
from app.services.rag_service import get_rag_service

# 上下文中保留的最近消息条数（5 轮对话，10 条消息）
MAX_RECENT_MESSAGES = 10
# 一次压缩处理的最多旧消息条数
COMPRESS_BATCH = 6


class QuickQAService:
    """快速问答 / 任务追问 服务（无状态，方法即用）。"""

    # ------------------------------------------------------------
    # 快速模式：直接询问 / 追问（带记忆 + 压缩）
    # ------------------------------------------------------------
    async def chat(self, session_id: str, question: str) -> dict[str, Any]:
        """在指定会话中回答用户问题。

        Args:
            session_id: 会话 ID
            question: 用户问题

        Returns:
            {
                "session_id", "answer", "references",
                "compressed", "summary", "tokens", "message_count"
            }
        """
        db = SessionLocal()
        try:
            session = db.get(QuickSession, session_id)
            if session is None:
                raise ValueError(f"会话不存在: {session_id}")

            # 1. RAG 检索增强：基于当前问题检索文献片段
            docs = await self._retrieve(question)
            context_text = self._format_context(docs)

            # 2. 加载历史消息（按时间升序）
            stmt = (
                select(QuickMessage)
                .where(QuickMessage.session_id == session_id)
                .order_by(QuickMessage.created_at.asc(), QuickMessage.id.asc())
            )
            all_messages = db.execute(stmt).scalars().all()

            # 3. 上下文压缩：早期消息折叠为摘要
            compressed = await self._maybe_compress(session, all_messages, db)

            # 4. 组装 prompt（摘要记忆 + 近期原文窗口 + 检索片段 + 当前问题）
            recent = all_messages[-MAX_RECENT_MESSAGES:]
            prompt = self._build_prompt(
                summary=session.summary,
                recent=recent,
                question=question,
                context_text=context_text,
            )
            system = (
                "你是一位油气勘探与地质学领域的资深专家，正在「快速问答模式」下与用户对话。\n"
                "对话背景说明：\n"
                "- 【前文摘要】是早期对话的压缩记忆，仅作背景参考。\n"
                "- 【历史对话】是近期的真实对话记录，回答时需保持上下文连贯，正确理解用户的追问。\n"
                "- 严格基于【文献参考资料】回答，禁止虚构；文献证据不足时明确说明。"
            )

            # 5. 调用 Qwen 生成回答
            qwen = get_qwen_client()
            answer = await qwen.chat(prompt, system=system, temperature=0.3)

            # 6. 保存本轮消息
            now_msgs = self._append_messages(
                db, session, question, answer, docs
            )
            db.commit()

            # 7. 刷新标题（首次提问时用问题作为标题）
            if session.title == "新对话" and question.strip():
                session.title = question.strip()[:60]
                db.add(session)
                db.commit()

            return {
                "session_id": session_id,
                "answer": answer,
                "references": docs,
                "compressed": compressed,
                "summary": session.summary,
                "tokens": len(answer),
                "message_count": now_msgs,
            }
        except Exception as e:
            logger.exception(f"[quick] 问答失败: session={session_id} | {e}")
            raise
        finally:
            db.close()

    # ------------------------------------------------------------
    # 专家模式：任务追问（基于研究背景 + RAG 检索 + 追问历史）
    # ------------------------------------------------------------
    async def task_followup(self, task_id: str, question: str) -> dict[str, Any]:
        """在已完成任务上追加追问，返回新的检索与回答。

        Args:
            task_id: 任务 ID
            question: 追问问题

        Returns:
            {
                "task_id", "answer", "references", "followup_id",
                "tokens", "followup_count"
            }
        """
        db = SessionLocal()
        try:
            task = db.get(Task, task_id)
            if task is None:
                raise ValueError(f"任务不存在: {task_id}")

            # 1. 加载任务研究背景（最新假设 + 证据链）
            background = self._load_task_background(task, db)

            # 2. RAG 检索增强
            docs = await self._retrieve(question)
            context_text = self._format_context(docs)

            # 3. 加载已有追问历史（前文记忆，最近 5 轮）
            stmt = (
                select(TaskFollowup)
                .where(TaskFollowup.task_id == task_id)
                .order_by(TaskFollowup.created_at.asc(), TaskFollowup.id.asc())
            )
            followups = db.execute(stmt).scalars().all()
            recent_followups = followups[-5:]

            # 4. 组装 prompt
            prompt = self._build_followup_prompt(
                task=task,
                background=background,
                recent_followups=recent_followups,
                question=question,
                context_text=context_text,
            )
            system = (
                "你是一位油气勘探与地质学领域的资深专家，正在「任务追问模式」下工作。\n"
                "你需要依据该任务既有的研究背景（最新假设、证据链）以及追问历史，"
                "对用户的新问题给出基于文献证据的专业解答。禁止虚构参考文献与数据。"
            )

            # 5. 调用 Qwen
            qwen = get_qwen_client()
            answer = await qwen.chat(prompt, system=system, temperature=0.3)

            # 6. 保存追问记录
            record = TaskFollowup(
                task_id=task_id,
                question=question,
                answer=answer,
                references=docs or None,
            )
            db.add(record)
            db.commit()
            db.refresh(record)

            logger.info(f"[followup] 任务追问完成: task={task_id}")
            return {
                "task_id": task_id,
                "followup_id": record.id,
                "answer": answer,
                "references": docs,
                "tokens": len(answer),
                "followup_count": len(followups) + 1,
            }
        except Exception as e:
            logger.exception(f"[followup] 任务追问失败: task={task_id} | {e}")
            raise
        finally:
            db.close()

    # ------------------------------------------------------------
    # 内部工具
    # ------------------------------------------------------------
    async def _retrieve(self, question: str, k: int = 3) -> list[dict[str, Any]]:
        """从 RAG 知识库检索文献片段（不可用时返回空列表）。"""
        rag = get_rag_service()
        if not rag.is_available:
            logger.warning("[quick] RAG 知识库不可用，本次回答无文献引用")
            return []
        try:
            docs = await rag.retrieve(question, k=k)
            return docs
        except Exception as e:
            logger.warning(f"[quick] RAG 检索失败: {e}")
            return []

    @staticmethod
    def _format_context(docs: list[dict[str, Any]]) -> str:
        """将检索片段格式化为上下文文本。"""
        if not docs:
            return "（当前知识库未配置或未检索到相关文献片段）"
        parts = []
        for i, doc in enumerate(docs, start=1):
            meta = doc.get("metadata") or {}
            source = (
                meta.get("source")
                or meta.get("filename")
                or meta.get("title")
                or "未知来源"
            )
            parts.append(f"[片段{i}]（来源: {source}）\n{doc.get('content', '')}")
        return "\n\n".join(parts)

    async def _maybe_compress(
        self,
        session: QuickSession,
        all_messages: list[QuickMessage],
        db: Any,
    ) -> bool:
        """将超出近期窗口的早期消息压缩为摘要。

        只处理尚未压缩（compressed_count 之后）且超出
        MAX_RECENT_MESSAGES 窗口的消息，避免重复压缩。
        """
        total = len(all_messages)
        already = session.compressed_count or 0
        # 尚未压缩的消息条数
        uncompressed = total - already
        # 超出近期窗口、需要折叠的条数
        overflow = uncompressed - MAX_RECENT_MESSAGES
        if overflow <= 0:
            return False

        batch = min(overflow, COMPRESS_BATCH)
        old_msgs = all_messages[already : already + batch]
        if not old_msgs:
            return False

        new_summary = await self._summarize(session.summary, old_msgs)
        session.summary = new_summary
        session.compressed_count = already + batch
        db.add(session)
        db.commit()
        logger.info(
            f"[quick] 上下文压缩: session={session.id} | 折叠 {batch} 条 | "
            f"compressed_count={session.compressed_count}"
        )
        return True

    async def _summarize(
        self,
        prev_summary: str | None,
        old_msgs: list[QuickMessage],
    ) -> str:
        """调用 Qwen 将早期对话压缩为摘要。"""
        dialogue = "\n".join(
            f"{'用户' if m.role == 'user' else '助手'}: {m.content}" for m in old_msgs
        )
        prompt = (
            f"请将以下对话内容压缩为一段简洁的要点摘要（中文，200 字以内），"
            f"保留用户关注的问题、关键结论与重要信息，供后续对话作为背景记忆。\n"
            f"若已有历史摘要，请将其与新内容合并去重。\n\n"
            f"【已有摘要】\n{prev_summary or '（无）'}\n\n"
            f"【新对话内容】\n{dialogue}\n\n"
            f"【压缩后的摘要】："
        )
        system = "你是对话记忆压缩引擎，负责将历史对话压缩为结构化摘要，要求客观、精炼、不遗漏关键信息。"
        qwen = get_qwen_client()
        return (await qwen.chat(prompt, system=system, temperature=0.2)).strip()

    def _build_prompt(
        self,
        summary: str | None,
        recent: list[QuickMessage],
        question: str,
        context_text: str,
    ) -> str:
        """组装快速模式的最终 prompt。"""
        parts: list[str] = []
        if summary:
            parts.append(f"【前文摘要】\n{summary}\n")
        if recent:
            lines = []
            for m in recent:
                who = "用户" if m.role == "user" else "助手"
                lines.append(f"{who}: {m.content}")
            parts.append("【历史对话】\n" + "\n".join(lines) + "\n")
        parts.append(f"【文献参考资料】\n{context_text}\n")
        parts.append(f"【用户提问】\n{question}\n")
        parts.append("请给出结构清晰、专业严谨的解答：")
        return "\n\n".join(parts)

    def _build_followup_prompt(
        self,
        task: Task,
        background: dict[str, Any],
        recent_followups: list[TaskFollowup],
        question: str,
        context_text: str,
    ) -> str:
        """组装任务追问的最终 prompt。"""
        parts: list[str] = []
        parts.append(
            f"【任务背景】\n"
            f"研究问题: {task.research_question}\n"
            f"研究方向: {task.direction}\n"
        )
        if background.get("hypothesis_title"):
            parts.append(f"最新假设: {background['hypothesis_title']}")
        if background.get("hypothesis_rationale"):
            parts.append(
                f"假设依据: {background['hypothesis_rationale'][:800]}"
            )
        if background.get("evidence"):
            parts.append(
                "任务证据链要点:\n"
                + "\n".join(f"- {e}" for e in background["evidence"])
            )
        if recent_followups:
            lines = []
            for f in recent_followups:
                lines.append(f"用户追问: {f.question}")
                lines.append(f"助手回答: {f.answer[:400]}")
            parts.append("【追问历史】\n" + "\n".join(lines) + "\n")
        parts.append(f"【文献参考资料】\n{context_text}\n")
        parts.append(f"【本次追问】\n{question}\n")
        parts.append("请结合任务背景、追问历史与文献证据，给出专业、连贯的解答：")
        return "\n\n".join(parts)

    def _load_task_background(self, task: Task, db: Any) -> dict[str, Any]:
        """加载任务的最新假设与证据链要点。"""
        bg: dict[str, Any] = {"hypothesis_title": None, "hypothesis_rationale": None}
        hyp_stmt = (
            select(Hypothesis)
            .where(
                Hypothesis.task_id == task.id,
                Hypothesis.is_latest == True,  # noqa: E712
            )
            .order_by(Hypothesis.version.desc())
            .limit(1)
        )
        hypothesis = db.execute(hyp_stmt).scalar_one_or_none()
        if hypothesis is not None:
            bg["hypothesis_title"] = hypothesis.title
            bg["hypothesis_rationale"] = hypothesis.rationale

        ev_stmt = (
            select(Evidence)
            .where(Evidence.task_id == task.id)
            .order_by(Evidence.created_at.asc())
            .limit(12)
        )
        ev_list = db.execute(ev_stmt).scalars().all()
        bg["evidence"] = [e.content[:150] for e in ev_list if e.content]
        return bg

    def _append_messages(
        self,
        db: Any,
        session: QuickSession,
        question: str,
        answer: str,
        docs: list[dict[str, Any]],
    ) -> int:
        """保存本轮 用户提问 + 助手回答，返回消息总数。"""
        from datetime import datetime, timedelta, timezone

        # 显式微秒级时间戳，保证"提问 -> 回答"严格有序
        # （避免 CURRENT_TIMESTAMP 秒级精度相同 + 随机 id 导致排序错乱）
        now = datetime.now(timezone.utc)
        db.add(
            QuickMessage(
                session_id=session.id,
                role="user",
                content=question,
                created_at=now,
            )
        )
        db.add(
            QuickMessage(
                session_id=session.id,
                role="assistant",
                content=answer,
                references=docs or None,
                tokens=len(answer),
                created_at=now + timedelta(microseconds=1),
            )
        )
        total = db.query(QuickMessage).filter(
            QuickMessage.session_id == session.id
        ).count()
        return total + 2  # 加上本轮的 提问 + 回答（尚未 flush）


# ===== 单例 =====
_quick_service: QuickQAService | None = None


def get_quick_qa_service() -> QuickQAService:
    """获取快速问答服务单例。"""
    global _quick_service
    if _quick_service is None:
        _quick_service = QuickQAService()
    return _quick_service
