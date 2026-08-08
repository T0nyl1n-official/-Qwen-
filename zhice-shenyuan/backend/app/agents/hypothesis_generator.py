"""假设生成 Agent。

基于文献证据、数据特征、地质知识，调用 Qwen 生成科学假设。
严格输出比赛要求的 12 个标准字段：
Problem Statement / Rationale / Technical Details / Datasets / Source / Target /
Paper Title / Paper Abstract / Methods / Experiments / Results / References

参考文献只允许引用已存在的 Evidence，禁止虚构。
"""

import json
from datetime import datetime, timezone
from typing import Any

from loguru import logger
from sqlalchemy import select

from app.agents.base import AgentContext, AgentResult, BaseAgent
from app.models.tables import AgentType, Evidence, Hypothesis
from app.services.event_bus import TaskEvent, emit_event


# 12 字段列表（比赛标准）
REQUIRED_FIELDS = [
    "problem_statement",
    "rationale",
    "technical_details",
    "datasets",
    "source",
    "target",
    "paper_title",
    "paper_abstract",
    "methods",
    "experiments",
    "results",
    "references",
]


class HypothesisGeneratorAgent(BaseAgent):
    """假设生成 Agent。"""

    agent_type = AgentType.HYPOTHESIS_GENERATOR
    display_name = "假设生成 Agent"

    async def run(self) -> AgentResult:
        # 收集上游证据
        evidence_list = await self._collect_evidence()

        # 调用 Qwen 生成假设（结构化 JSON）
        hypothesis_data = await self._generate_hypothesis(evidence_list)

        # 校验 12 字段完整性
        hypothesis_data = self._validate_and_fill(hypothesis_data)

        # 提取参考文献（从证据中提取，禁止虚构，含 DOI 验证降级）
        references = await self._extract_references_from_evidence(evidence_list)
        hypothesis_data["references"] = references

        # 保存到数据库
        hypothesis = await self._save_hypothesis(hypothesis_data)

        return AgentResult(
            agent_type=self.agent_type.value,
            status="success",
            output={
                "hypothesis_id": hypothesis.id,
                "title": hypothesis.title,
                "version": hypothesis.version,
                "evidence_count": len(evidence_list),
                "references_count": len(references),
            },
            summary=f"生成假设: {hypothesis.title}（v{hypothesis.version}）",
        )

    async def _collect_evidence(self) -> list[Evidence]:
        """收集上游 Agent 写入的证据。"""
        # 优先使用上游结果中的证据摘要
        upstream = self.context.upstream_results

        stmt = select(Evidence).where(Evidence.task_id == self.task.id)
        result = self.db.execute(stmt).scalars().all()
        logger.info(f"收集到 {len(result)} 条证据")
        return list(result)

    async def _generate_hypothesis(
        self, evidence_list: list[Evidence]
    ) -> dict[str, Any]:
        """调用 Qwen 生成结构化假设。"""
        # 构建证据摘要
        evidence_text = "\n\n".join(
            f"[E{i+1}] ({e.evidence_type}) 来源: {e.source_title or '未知'}\n"
            f"{e.content[:500]}"
            for i, e in enumerate(evidence_list[:20])
        )

        prompt = (
            f"研究问题：{self.context.research_question}\n"
            f"研究方向：{self.context.direction}\n\n"
            "可用证据：\n"
            f"{evidence_text}\n\n"
            "请基于上述证据，生成一个油气勘探科学假设，"
            "严格输出以下 12 个字段的 JSON 对象：\n"
            "1. title: 假设标题\n"
            "2. problem_statement: 明确油气勘探中的具体局限\n"
            "3. rationale: 从事实到假设的逻辑链条（归纳/演绎/类比）\n"
            "4. technical_details: 验证所需技术（地震属性/测井解释/机器学习/GNN/贝叶斯等）\n"
            "5. datasets: 使用的真实合规数据来源\n"
            "6. source: 假设推演依据的历史数据和文献证据\n"
            "7. target: 后续验证需要采集的数据特征\n"
            "8. paper_title: 学术化论文标题\n"
            "9. paper_abstract: 背景/方法/预期结果完整摘要\n"
            "10. methods: 具体实施步骤/模型架构/实验流程\n"
            "11. experiments: Baselines 和 Metrics\n"
            "12. results: 初步可行性验证/公式推导/小样本实验结果\n\n"
            "注意：参考文献只允许引用上述证据中的真实文献，禁止虚构。"
        )

        await emit_event(
            TaskEvent(
                event="agent_progress",
                task_id=self.task.id,
                agent_type=self.agent_type.value,
                message="正在调用 Qwen 生成科学假设（12 字段）...",
            )
        )

        return await self.qwen.chat_json(prompt, system="你是油气勘探科学假设生成专家。")

    def _validate_and_fill(
        self, data: dict[str, Any]
    ) -> dict[str, Any]:
        """校验 12 字段完整性，缺失字段填充默认提示。"""
        for field in REQUIRED_FIELDS:
            if field not in data or not data[field]:
                data[field] = f"（待补充：{field}）"
        # title 不在 12 字段中但需要
        if "title" not in data or not data["title"]:
            data["title"] = data.get("paper_title", "未命名假设")
        return data

    async def _extract_references_from_evidence(
        self, evidence_list: list[Evidence]
    ) -> list[dict[str, Any]]:
        """从证据中提取参考文献（去重，禁止虚构）。

        对每条证据的 DOI 调用 doi_validator 验证有效性：
        - 有效 DOI 保留并标记 doi_status=valid
        - 无效 DOI 移除 doi 字段，标记 doi_status=invalid_or_missing
        """
        from app.services.doi_validator import sanitize_reference, validate_doi

        seen_dois: set[str] = set()
        seen_titles: set[str] = set()
        references: list[dict[str, Any]] = []

        for ev in evidence_list:
            if not ev.source_title:
                continue
            # 去重
            key = ev.source_doi or ev.source_title
            if key in seen_dois or ev.source_title in seen_titles:
                continue
            if ev.source_doi:
                seen_dois.add(ev.source_doi)
            seen_titles.add(ev.source_title)

            ref = {
                "title": ev.source_title,
                "authors": [
                    a.strip() for a in (ev.source_authors or "").split(",") if a.strip()
                ],
                "year": ev.source_year,
                "doi": ev.source_doi,
                "evidence_id": ev.id,
            }
            # DOI 验证降级
            if ev.source_doi:
                doi_valid = await validate_doi(ev.source_doi)
                ref = sanitize_reference(ref, doi_valid)
            references.append(ref)

        return references

    @staticmethod
    def _to_text(value: Any) -> str:
        """将任意类型的值转换为适合存储到 Text 列的字符串。

        Qwen 真实模式可能返回 list/dict，但数据库 Text 列只接受字符串。
        - str: 原样返回
        - list: 每个元素换行连接（如果是 dict 元素则 JSON 序列化）
        - dict: JSON 序列化（保留缩进）
        - None: 空字符串
        """
        if value is None:
            return ""
        if isinstance(value, str):
            return value
        if isinstance(value, list):
            # list 元素如果是字符串，用换行连接；否则 JSON 序列化每个元素
            if all(isinstance(item, str) for item in value):
                return "\n".join(value)
            return json.dumps(value, ensure_ascii=False, indent=2)
        if isinstance(value, dict):
            return json.dumps(value, ensure_ascii=False, indent=2)
        return str(value)

    async def _save_hypothesis(
        self, data: dict[str, Any]
    ) -> Hypothesis:
        """保存假设到数据库。"""
        # 将旧版本标记为非最新
        stmt = select(Hypothesis).where(
            Hypothesis.task_id == self.task.id,
            Hypothesis.is_latest.is_(True),
        )
        old_versions = self.db.execute(stmt).scalars().all()
        for old in old_versions:
            old.is_latest = False
        self.db.flush()

        new_version = (max([h.version for h in old_versions], default=0)) + 1

        hypothesis = Hypothesis(
            task_id=self.task.id,
            title=self._to_text(data.get("title", "")),
            version=new_version,
            is_latest=True,
            problem_statement=self._to_text(data.get("problem_statement", "")),
            rationale=self._to_text(data.get("rationale", "")),
            technical_details=self._to_text(data.get("technical_details", "")),
            datasets=self._to_text(data.get("datasets", "")),
            source=self._to_text(data.get("source", "")),
            target=self._to_text(data.get("target", "")),
            paper_title=self._to_text(data.get("paper_title", "")),
            paper_abstract=self._to_text(data.get("paper_abstract", "")),
            methods=self._to_text(data.get("methods", "")),
            experiments=self._to_text(data.get("experiments", "")),
            results=self._to_text(data.get("results", "")),
            references=data.get("references", []),
        )
        self.db.add(hypothesis)
        self.db.commit()
        self.db.refresh(hypothesis)

        logger.info(
            f"保存假设 v{new_version}: {hypothesis.title} | id={hypothesis.id}"
        )
        return hypothesis
