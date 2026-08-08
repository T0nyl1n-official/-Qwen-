"""辩论编排 Agent。

对最新假设编排多轮三方辩论：
- 支持者 (Supporter)：论证假设的合理性与证据支持
- 反对者 (Opponent)：指出假设的弱点、反例与风险
- 方法论审查者 (Methodology Reviewer)：审查验证方法的严谨性

每轮生成各方论点，最终汇总辩论记录与综合结论，
保存为证据 (evidence_type="辩论记录")。
"""

from typing import Any, Callable

from sqlalchemy import select

from app.agents.base import AgentContext, AgentResult, BaseAgent
from app.models.tables import AgentType, Evidence, Hypothesis
from app.services.event_bus import TaskEvent, emit_event


# 辩论角色
ROLE_SUPPORTER = "supporter"
ROLE_OPPONENT = "opponent"
ROLE_METHODOLOGY = "methodology_reviewer"

ROLE_LABELS: dict[str, str] = {
    ROLE_SUPPORTER: "支持者",
    ROLE_OPPONENT: "反对者",
    ROLE_METHODOLOGY: "方法论审查者",
}


class DebateAgent(BaseAgent):
    """辩论编排 Agent。"""

    agent_type = AgentType.DEBATE
    display_name = "辩论编排 Agent"

    async def run(self) -> AgentResult:
        hypothesis = await self._load_latest_hypothesis()
        if not hypothesis:
            return AgentResult(
                agent_type=self.agent_type.value,
                status="failed",
                error="无最新假设可供辩论",
                summary="辩论编排失败：未找到最新假设",
            )

        await emit_event(
            TaskEvent(
                event="agent_progress",
                task_id=self.task.id,
                agent_type=self.agent_type.value,
                message=f"开始多轮辩论: {hypothesis.title}",
            )
        )

        transcript: list[dict[str, Any]] = []

        # 三轮辩论：支持者 → 反对者 → 方法论审查者
        role_prompts: list[tuple[str, Callable[[Hypothesis, str], str]]] = [
            (ROLE_SUPPORTER, self._supporter_prompt),
            (ROLE_OPPONENT, self._opponent_prompt),
            (ROLE_METHODOLOGY, self._methodology_prompt),
        ]

        for role, prompt_builder in role_prompts:
            await emit_event(
                TaskEvent(
                    event="agent_progress",
                    task_id=self.task.id,
                    agent_type=self.agent_type.value,
                    message=f"辩论第 {len(transcript) + 1} 轮：{ROLE_LABELS[role]} 发言...",
                )
            )
            argument = await self._generate_argument(
                hypothesis, role, prompt_builder, transcript
            )
            transcript.append(
                {
                    "round": len(transcript) + 1,
                    "role": role,
                    "role_label": ROLE_LABELS[role],
                    "argument": argument,
                }
            )

        # 综合结论
        summary = await self._generate_summary(hypothesis, transcript)

        content = self._build_content(hypothesis, transcript, summary)
        evidence = Evidence(
            task_id=self.task.id,
            evidence_type="辩论记录",
            content=content,
            source_title=f"辩论编排 Agent 记录（假设 v{hypothesis.version}）",
            confidence=0.8,
        )
        self.db.add(evidence)
        self.db.commit()
        self.db.refresh(evidence)

        return AgentResult(
            agent_type=self.agent_type.value,
            status="success",
            output={
                "hypothesis_id": hypothesis.id,
                "hypothesis_version": hypothesis.version,
                "evidence_id": evidence.id,
                "rounds": len(transcript),
                "transcript": transcript,
                "summary": summary,
            },
            summary=f"辩论完成：{len(transcript)} 轮，已保存辩论记录",
        )

    async def _load_latest_hypothesis(self) -> Hypothesis | None:
        stmt = (
            select(Hypothesis)
            .where(
                Hypothesis.task_id == self.task.id,
                Hypothesis.is_latest == True,  # noqa: E712
            )
            .order_by(Hypothesis.version.desc())
            .limit(1)
        )
        return self.db.execute(stmt).scalar_one_or_none()

    async def _generate_argument(
        self,
        hypothesis: Hypothesis,
        role: str,
        prompt_builder: Callable[[Hypothesis, str], str],
        prior_transcript: list[dict[str, Any]],
    ) -> str:
        if self.qwen.is_mock:
            return self._mock_argument(role)

        prior = ""
        if prior_transcript:
            prior = "已有发言：\n" + "\n".join(
                f"- {t['role_label']}：{t['argument'][:200]}"
                for t in prior_transcript
            ) + "\n\n"

        prompt = prompt_builder(hypothesis, prior)
        return await self.qwen.chat(
            prompt,
            system="你是油气勘探科研辩论参与者，观点需有理有据、聚焦假设本身。",
        )

    def _supporter_prompt(self, hypothesis: Hypothesis, prior: str) -> str:
        return (
            "你作为【支持者】，请论证以下假设的合理性与证据支持，"
            "强调其创新性与潜在价值。至少给出 3 条论据。\n\n"
            f"{prior}"
            f"假设标题：{hypothesis.title}\n"
            f"Rationale：{hypothesis.rationale}\n"
            f"Results：{hypothesis.results}\n"
        )

    def _opponent_prompt(self, hypothesis: Hypothesis, prior: str) -> str:
        return (
            "你作为【反对者】，请指出以下假设的弱点、反例与风险，"
            "质疑其逻辑链条与可验证性。至少给出 3 条反驳论据。\n\n"
            f"{prior}"
            f"假设标题：{hypothesis.title}\n"
            f"Rationale：{hypothesis.rationale}\n"
            f"Methods：{hypothesis.methods}\n"
            f"Results：{hypothesis.results}\n"
        )

    def _methodology_prompt(self, hypothesis: Hypothesis, prior: str) -> str:
        return (
            "你作为【方法论审查者】，请审查以下假设验证方法的严谨性，"
            "关注实验设计、数据充分性、指标合理性、可复现性。至少给出 3 条意见。\n\n"
            f"{prior}"
            f"假设标题：{hypothesis.title}\n"
            f"Technical Details：{hypothesis.technical_details}\n"
            f"Methods：{hypothesis.methods}\n"
            f"Experiments：{hypothesis.experiments}\n"
        )

    async def _generate_summary(
        self, hypothesis: Hypothesis, transcript: list[dict[str, Any]]
    ) -> str:
        if self.qwen.is_mock:
            return self._mock_summary()
        transcript_text = "\n\n".join(
            f"【{t['role_label']}】\n{t['argument']}" for t in transcript
        )
        prompt = (
            "请基于以下三方辩论记录，给出综合结论：假设的总体可信度、"
            "主要争议点、需进一步验证的关键问题与改进方向。\n\n"
            f"假设标题：{hypothesis.title}\n\n"
            f"辩论记录：\n{transcript_text}\n"
        )
        return await self.qwen.chat(
            prompt, system="你是科研辩论主持人，给出客观综合结论。"
        )

    def _build_content(
        self,
        hypothesis: Hypothesis,
        transcript: list[dict[str, Any]],
        summary: str,
    ) -> str:
        rounds_md = "\n\n".join(
            f"## 第 {t['round']} 轮：{t['role_label']}\n\n{t['argument']}"
            for t in transcript
        )
        return (
            f"# 辩论记录\n\n"
            f"## 辩论对象\n{hypothesis.title}（v{hypothesis.version}）\n\n"
            f"{rounds_md}\n\n"
            f"## 综合结论\n\n{summary}"
        )

    def _mock_argument(self, role: str) -> str:
        presets: dict[str, str] = {
            ROLE_SUPPORTER: (
                "1. 假设将断裂-热液-溶蚀三因素耦合，提供了碳酸盐岩储层预测的新视角，"
                "具有明显创新性。\n"
                "2. 文献证据显示断裂带附近孔隙度提升 8-15%，测井数据中高伽马异常带与裂缝带重合，"
                "为假设提供了多源证据支持。\n"
                "3. 构造转换带裂缝密度最高且对应高产气层，与假设预测一致，"
                "具备初步可验证性。"
            ),
            ROLE_OPPONENT: (
                "1. 由断裂密度推导至甜点区的过程缺少定量阈值，存在逻辑跳跃。\n"
                "2. 仅 5 口井的样本量难以支撑 F1=0.78 的泛化结论，过拟合风险高。\n"
                "3. 热液活动期次与溶蚀改造的因果关系尚未被流体包裹体证据确认，"
                "耦合机制可能被高估。"
            ),
            ROLE_METHODOLOGY: (
                "1. 实验未设计消融实验解耦三因素贡献，无法证明耦合建模的必要性。\n"
                "2. 贝叶斯先验来源未说明，主观先验可能影响甜点区概率图的客观性。\n"
                "3. 外部验证井的可获得性与数据合规性未明确，验证路径存在执行风险。"
            ),
        }
        return presets.get(role, "（无预设论点）")

    def _mock_summary(self) -> str:
        return (
            "综合三方辩论：假设在创新性与多源证据一致性方面具有优势，"
            "但在定量阈值、样本充分性、消融实验与先验客观性方面存在争议。"
            "建议补充断裂密度定量阈值、消融实验、外部验证井可获得性说明后，"
            "再次评审假设的可信度。"
        )
