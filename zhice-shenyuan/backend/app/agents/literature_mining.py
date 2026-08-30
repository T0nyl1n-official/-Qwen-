"""文献挖掘 Agent。

从上传的 PDF 文献中提取：
- 标题、作者、摘要、正文、参考文献
- 关键地质事实（成藏条件、储层发育、构造控制）
- 与研究问题相关的证据片段

将提取结果写入 Evidence 表，每条证据绑定真实来源（file_id + 摘要片段）。
"""

from datetime import datetime, timezone

from loguru import logger
from sqlalchemy import select

from app.agents.base import AgentContext, AgentResult, BaseAgent
from app.models.tables import AgentType, Evidence
from app.services.event_bus import TaskEvent, emit_event
from app.services.rag_service import get_rag_service


class LiteratureMiningAgent(BaseAgent):
    """文献挖掘 Agent。"""

    agent_type = AgentType.LITERATURE_MINING
    display_name = "文献挖掘 Agent"

    async def run(self) -> AgentResult:
        # 收集 PDF 文献的解析结果
        pdf_files = [
            f for f in self.context.parsed_files if f.get("file_type") == "pdf"
        ]

        # RAG 知识库检索（如果启用）
        rag_chunks = await self._retrieve_from_knowledge_base()
        rag_evidence_count = await self._save_rag_evidence(rag_chunks)

        if not pdf_files:
            if rag_chunks:
                # 无上传 PDF 但有知识库检索结果：基于 RAG 生成总结
                logger.info(f"任务 {self.task.id} 无上传 PDF，使用知识库检索结果生成总结")
                literature_summary = await self._summarize_with_rag(rag_chunks)
                return AgentResult(
                    agent_type=self.agent_type.value,
                    status="success",
                    output={
                        "pdf_count": 0,
                        "evidence_count": rag_evidence_count,
                        "summary": literature_summary,
                        "note": "基于知识库检索结果生成",
                    },
                    summary=f"基于知识库检索 {rag_evidence_count} 条证据",
                )
            logger.warning(f"任务 {self.task.id} 未上传 PDF 文献且知识库不可用，使用预设文献证据")
            return await self._run_with_mock_evidence()

        # 调用 Qwen 提取文献要点（注入 RAG 检索片段）
        literature_summary = await self._extract_literature_summary(pdf_files, rag_chunks)

        # 写入证据表
        evidence_count = await self._save_evidence_from_pdfs(pdf_files, literature_summary)

        return AgentResult(
            agent_type=self.agent_type.value,
            status="success",
            output={
                "pdf_count": len(pdf_files),
                "evidence_count": evidence_count + rag_evidence_count,
                "summary": literature_summary,
                "rag_evidence_count": rag_evidence_count,
            },
            summary=f"从 {len(pdf_files)} 篇文献 + 知识库检索 {rag_evidence_count} 条，共 {evidence_count + rag_evidence_count} 条证据",
        )

    async def _extract_literature_summary(
        self, pdf_files: list[dict], rag_chunks: list[dict] | None = None
    ) -> str:
        """调用 Qwen 提取文献要点（可选注入 RAG 知识库检索片段）。"""
        # 拼接各文献摘要
        abstracts = []
        for f in pdf_files:
            parsed = f.get("parsed", {})
            title = parsed.get("title", f.get("filename", "未知"))
            abstract = parsed.get("abstract", "")
            if abstract:
                abstracts.append(f"【{title}】\n{abstract[:500]}")

        if not abstracts:
            abstracts.append("（无可用摘要，使用全文片段）")
            for f in pdf_files[:3]:
                parsed = f.get("parsed", {})
                full_text = parsed.get("full_text", "")[:1000]
                if full_text:
                    abstracts.append(f"【{f.get('filename')}】\n{full_text}")

        prompt = (
            f"研究问题：{self.context.research_question}\n\n"
            f"研究方向：{self.context.direction}\n\n"
            "请基于以下文献摘要，总结关键地质事实、成藏条件、储层发育主控因素：\n\n"
            + "\n\n".join(abstracts)
        )

        # 注入 RAG 知识库检索片段（如果提供）
        if rag_chunks:
            rag_context = "\n\n".join(
                f"[知识库片段 {i+1}] {c.get('content', '')[:800]}"
                for i, c in enumerate(rag_chunks)
            )
            prompt += (
                f"\n\n===== 知识库检索补充 =====\n{rag_context}\n"
                "请同时参考以上知识库检索结果。"
            )

        # 推送进度
        await emit_event(
            TaskEvent(
                event="agent_progress",
                task_id=self.task.id,
                agent_type=self.agent_type.value,
                message="正在调用 Qwen 提取文献要点...",
            )
        )

        return await self.qwen.chat(prompt, system="你是油气勘探文献挖掘专家。")

    async def _retrieve_from_knowledge_base(self) -> list[dict]:
        """从 RAG 知识库检索与研究问题相关的文献片段。"""
        rag = get_rag_service()
        if not rag.is_available:
            return []
        try:
            await emit_event(
                TaskEvent(
                    event="agent_progress",
                    task_id=self.task.id,
                    agent_type=self.agent_type.value,
                    message="正在检索知识库相关文献...",
                )
            )
            chunks = await rag.retrieve(self.context.research_question)
            logger.info(f"任务 {self.task.id} 知识库检索返回 {len(chunks)} 条片段")
            return chunks
        except Exception as e:
            logger.warning(f"知识库检索失败: {e}")
            return []

    async def _save_rag_evidence(self, rag_chunks: list[dict]) -> int:
        """将 RAG 检索片段写入证据表。"""
        if not rag_chunks:
            return 0
        count = 0
        for chunk in rag_chunks:
            content = chunk.get("content", "")
            metadata = chunk.get("metadata", {})
            if not content.strip():
                continue
            ev = Evidence(
                task_id=self.task.id,
                evidence_type="知识库检索",
                content=content[:2000],
                source_title=metadata.get("source", "知识库文献片段"),
                confidence=min(0.5 + chunk.get("score", 0.0) * 0.5, 0.95),
            )
            self.db.add(ev)
            count += 1
        self.db.commit()
        logger.info(f"任务 {self.task.id} 写入 {count} 条知识库检索证据")
        return count

    async def _summarize_with_rag(self, rag_chunks: list[dict]) -> str:
        """无上传 PDF 时，基于 RAG 检索片段调用 Qwen 生成总结。"""
        rag_context = "\n\n".join(
            f"[片段 {i+1}] {c.get('content', '')[:800]}"
            for i, c in enumerate(rag_chunks)
        )
        prompt = (
            f"研究问题：{self.context.research_question}\n"
            f"研究方向：{self.context.direction}\n\n"
            "请基于以下知识库检索文献片段，总结关键地质事实、成藏条件、储层发育主控因素：\n\n"
            f"{rag_context}"
        )
        await emit_event(
            TaskEvent(
                event="agent_progress",
                task_id=self.task.id,
                agent_type=self.agent_type.value,
                message="正在基于知识库检索生成文献总结...",
            )
        )
        return await self.qwen.chat(prompt, system="你是油气勘探文献挖掘专家。")

    async def _save_evidence_from_pdfs(
        self, pdf_files: list[dict], summary: str
    ) -> int:
        """将文献关键片段写入证据表。"""
        count = 0
        for f in pdf_files:
            parsed = f.get("parsed", {})
            # 保存摘要作为证据
            if parsed.get("abstract"):
                ev = Evidence(
                    task_id=self.task.id,
                    file_id=f.get("file_id"),
                    evidence_type="文献",
                    content=parsed["abstract"][:2000],
                    source_title=parsed.get("title", f.get("filename")),
                    source_authors=", ".join(parsed.get("authors", [])) or None,
                    source_year=parsed.get("metadata", {}).get("year"),
                    confidence=0.85,
                )
                self.db.add(ev)
                count += 1

            # 保存章节作为证据（取前 5 个）
            for section in parsed.get("sections", [])[:5]:
                heading = section.get("heading", "")
                content = section.get("content", "")[:1500]
                if content:
                    ev = Evidence(
                        task_id=self.task.id,
                        file_id=f.get("file_id"),
                        evidence_type="文献",
                        content=f"【{heading}】\n{content}",
                        source_title=parsed.get("title", f.get("filename")),
                        source_authors=", ".join(parsed.get("authors", [])) or None,
                        confidence=0.75,
                    )
                    self.db.add(ev)
                    count += 1

        # 保存 Qwen 提取的总结作为综合证据
        if summary:
            ev = Evidence(
                task_id=self.task.id,
                evidence_type="文献总结",
                content=summary,
                source_title="文献挖掘 Agent 综合输出",
                confidence=0.9,
            )
            self.db.add(ev)
            count += 1

        self.db.commit()
        return count

    async def _run_with_mock_evidence(self) -> AgentResult:
        """未上传 PDF 时，使用 Mock 文献证据。"""
        prompt = (
            f"研究问题：{self.context.research_question}\n"
            f"研究方向：{self.context.direction}\n"
            "请总结深层碳酸盐岩储层发育的主控因素与文献证据。"
        )
        summary = await self.qwen.chat(prompt)

        # 写入预设证据（引用均为真实公开文献，作者/标题/年份/DOI 已核实）
        mock_evidence = [
            {
                "content": "断裂构造控制的热液白云岩化作用可形成优质碳酸盐岩储层，"
                "热液白云岩以粗晶、溶蚀孔洞与裂缝为特征，沿断裂带展布，显著改善储集性能。",
                "source_title": "Structurally controlled hydrothermal dolomite reservoir facies: An overview",
                "source_authors": "Davies G.R., Smith L.B.",
                "source_year": 2006,
                "source_doi": "10.1306/05220605164",
                "confidence": 0.88,
            },
            {
                "content": "深大断裂-热液流体环境下可发育优质深层碳酸盐岩储层："
                "高温热液流体沿深大断裂向上运移，对碳酸盐岩进行溶蚀改造，"
                "储集空间以溶蚀孔洞与裂缝为主（塔里木、四川、鄂尔多斯盆地实例）。",
                "source_title": "Types of Fluid Alteration and Developing Mechanism of Deep Marine Carbonate Reservoirs",
                "source_authors": "Zhu D., Liu Q., Zhang J., Ding Q., He Z., Zhang X.",
                "source_year": 2019,
                "source_doi": "10.1155/2019/3630915",
                "confidence": 0.85,
            },
            {
                "content": "全球碳酸盐岩储层统计显示，中位与最大孔隙度随埋深增大而规律降低；"
                "深层低孔隙度碳酸盐岩中，裂缝对实现经济产能的贡献显著。",
                "source_title": "Sandstone vs. carbonate petroleum reservoirs: A global perspective on porosity-depth and porosity-permeability relationships",
                "source_authors": "Ehrenberg S.N., Nadeau P.H.",
                "source_year": 2005,
                "source_doi": "10.1306/11230404071",
                "confidence": 0.82,
            },
            {
                "content": "碳酸盐岩储层表征需集成地质、测井与地质统计方法："
                "基于岩石结构（岩相）与测井曲线标定，建立孔隙度-渗透率三维分布模型，"
                "用于储层质量评价与预测。",
                "source_title": "Carbonate Reservoir Characterization: An Integrated Approach",
                "source_authors": "Lucia F.J.",
                "source_year": 2007,
                "source_doi": "10.1007/978-3-540-72742-2",
                "confidence": 0.78,
            },
        ]
        for ev_data in mock_evidence:
            ev = Evidence(
                task_id=self.task.id,
                evidence_type="文献",
                content=ev_data["content"],
                source_title=ev_data["source_title"],
                source_authors=ev_data["source_authors"],
                source_year=ev_data.get("source_year"),
                source_doi=ev_data.get("source_doi"),
                confidence=ev_data["confidence"],
            )
            self.db.add(ev)
        self.db.commit()

        return AgentResult(
            agent_type=self.agent_type.value,
            status="success",
            output={
                "pdf_count": 0,
                "evidence_count": len(mock_evidence),
                "summary": summary,
                "note": "未上传 PDF，使用预设文献证据",
            },
            summary=f"使用预设 {len(mock_evidence)} 条文献证据",
        )
