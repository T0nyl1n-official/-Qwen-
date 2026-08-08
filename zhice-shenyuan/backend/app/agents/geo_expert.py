"""地质专家 Agent。

基于文献证据和数据分析结果，提供地质机制解释：
- 成藏条件分析（烃源岩、储层、盖层、圈闭、运移、保存）
- 储层发育主控因素
- 构造控制作用
- 沉积环境与成岩作用

输出地质知识证据，为假设生成提供专业地质支撑。
"""

from typing import Any

from loguru import logger
from sqlalchemy import select

from app.agents.base import AgentContext, AgentResult, BaseAgent
from app.models.tables import AgentType, Evidence
from app.rag.terminology import build_terminology_context, extract_terms
from app.services.event_bus import TaskEvent, emit_event


class GeoExpertAgent(BaseAgent):
    """地质专家 Agent。"""

    agent_type = AgentType.GEO_EXPERT
    display_name = "地质专家 Agent"

    async def run(self) -> AgentResult:
        # 收集上游证据
        evidence_list = await self._collect_evidence()
        if not evidence_list:
            logger.warning(f"任务 {self.task.id} 无上游证据可供地质解释")
            return AgentResult(
                agent_type=self.agent_type.value,
                status="success",
                output={"evidence_count": 0, "interpretation": ""},
                summary="无上游证据可供地质解释",
            )

        await emit_event(
            TaskEvent(
                event="agent_progress",
                task_id=self.task.id,
                agent_type=self.agent_type.value,
                message=f"正在分析 {len(evidence_list)} 条证据的地质含义...",
            )
        )

        # 调用 Qwen 生成地质解释
        interpretation = await self._generate_interpretation(evidence_list)

        # 提取地质术语
        geo_terms = extract_terms(interpretation)

        # 写入地质知识证据
        evidence_count = await self._save_geo_evidence(interpretation, geo_terms)

        return AgentResult(
            agent_type=self.agent_type.value,
            status="success",
            output={
                "input_evidence_count": len(evidence_list),
                "output_evidence_count": evidence_count,
                "interpretation": interpretation,
                "geo_terms": geo_terms,
            },
            summary=f"基于 {len(evidence_list)} 条证据生成地质解释，提取 {len(geo_terms)} 个地质术语",
        )

    async def _collect_evidence(self) -> list[Evidence]:
        """收集上游 Agent 产生的证据。"""
        stmt = (
            select(Evidence)
            .where(Evidence.task_id == self.task.id)
            .order_by(Evidence.created_at.asc())
        )
        return list(db_evidence for db_evidence in self.db.execute(stmt).scalars().all())

    async def _generate_interpretation(
        self, evidence_list: list[Evidence]
    ) -> str:
        """调用 Qwen 生成地质机制解释。"""
        # 拼接证据摘要
        evidence_text = []
        for ev in evidence_list[:15]:  # 限制 15 条避免 prompt 过长
            source = ev.source_title or "未知来源"
            evidence_text.append(f"- [{ev.evidence_type}] {ev.content[:300]} (来源: {source})")

        # 术语表上下文
        term_context = build_terminology_context(max_terms=20)

        prompt = (
            f"研究问题：{self.context.research_question}\n"
            f"研究方向：{self.context.direction}\n\n"
            f"{term_context}\n\n"
            "请基于以下证据，从地质专家角度分析：\n"
            "1. 成藏条件（烃源岩、储层、盖层、圈闭、运移、保存）\n"
            "2. 储层发育主控因素\n"
            "3. 构造对储层的控制作用\n"
            "4. 对甜点区预测的地质启示\n\n"
            "证据列表：\n"
            + "\n".join(evidence_text)
        )

        await emit_event(
            TaskEvent(
                event="agent_progress",
                task_id=self.task.id,
                agent_type=self.agent_type.value,
                message="正在调用 Qwen 生成地质机制解释...",
            )
        )

        return await self.qwen.chat(
            prompt,
            system="你是资深油气地质专家，擅长碳酸盐岩储层评价和成藏条件分析。请给出专业、有依据的地质解释。",
        )

    async def _save_geo_evidence(
        self, interpretation: str, geo_terms: list[str]
    ) -> int:
        """将地质解释写入证据表。"""
        # 保存综合地质解释
        ev = Evidence(
            task_id=self.task.id,
            evidence_type="地质知识",
            content=interpretation,
            source_title="地质专家 Agent 综合解释",
            confidence=0.85,
        )
        self.db.add(ev)

        # 如果提取到关键术语，保存术语关联证据
        if geo_terms:
            terms_str = "、".join(geo_terms[:20])
            ev_terms = Evidence(
                task_id=self.task.id,
                evidence_type="地质术语",
                content=f"识别到的关键地质术语：{terms_str}",
                source_title="地质专家 Agent 术语提取",
                confidence=0.95,
            )
            self.db.add(ev_terms)

        self.db.commit()
        return 2 if geo_terms else 1
