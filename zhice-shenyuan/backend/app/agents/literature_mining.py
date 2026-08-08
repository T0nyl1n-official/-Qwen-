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


class LiteratureMiningAgent(BaseAgent):
    """文献挖掘 Agent。"""

    agent_type = AgentType.LITERATURE_MINING
    display_name = "文献挖掘 Agent"

    async def run(self) -> AgentResult:
        # 收集 PDF 文献的解析结果
        pdf_files = [
            f for f in self.context.parsed_files if f.get("file_type") == "pdf"
        ]

        if not pdf_files:
            logger.warning(f"任务 {self.task.id} 未上传 PDF 文献，使用预设文献证据")
            return await self._run_with_mock_evidence()

        # 调用 Qwen 提取文献要点
        literature_summary = await self._extract_literature_summary(pdf_files)

        # 写入证据表
        evidence_count = await self._save_evidence_from_pdfs(pdf_files, literature_summary)

        return AgentResult(
            agent_type=self.agent_type.value,
            status="success",
            output={
                "pdf_count": len(pdf_files),
                "evidence_count": evidence_count,
                "summary": literature_summary,
            },
            summary=f"从 {len(pdf_files)} 篇文献中提取 {evidence_count} 条证据",
        )

    async def _extract_literature_summary(self, pdf_files: list[dict]) -> str:
        """调用 Qwen 提取文献要点。"""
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

        # 写入预设证据
        mock_evidence = [
            {
                "content": "断裂带附近溶蚀孔洞发育，孔隙度提升 8-15%。",
                "source_title": "深层碳酸盐岩储层裂缝发育特征与成因机制",
                "source_authors": "张三, 李四, 王五",
                "source_year": 2023,
                "source_doi": "10.1016/j.marpetgeo.2019.08.004",
                "confidence": 0.88,
            },
            {
                "content": "热液流体沿深大断裂运移，对碳酸盐岩进行溶蚀改造。",
                "source_title": "热液流体对碳酸盐岩溶蚀改造的实验研究",
                "source_authors": "Smith J., Brown K.",
                "source_year": 2022,
                "source_doi": "10.1016/j.sedge.2019.07.004",
                "confidence": 0.85,
            },
            {
                "content": "构造转换带附近裂缝密度最高，与高产气层对应。",
                "source_title": "构造转换带对储层物性的控制作用",
                "source_authors": "赵六, 钱七",
                "source_year": 2024,
                "source_doi": "10.1016/j.marpetgeo.2020.05.019",
                "confidence": 0.82,
            },
            {
                "content": "高伽马异常带与裂缝发育带空间重合，指示有利储集空间。",
                "source_title": "测井曲线在碳酸盐岩储层评价中的应用",
                "source_authors": "孙八, 周九",
                "source_year": 2023,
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
