"""人在回路反馈 Agent。

接收用户反馈，基于反馈类型对最新假设进行迭代优化：
- 更偏地质机制：强化地质机制解释，补充成藏条件分析
- 更偏工程验证：强化工程验证方案，补充数据采集计划
- 提高创新性：引入跨学科方法，强调新颖性
- 补充参考文献：从证据中提取更多引用
- 重新设计实验：重新设计 Baselines 和 Metrics

生成新版本假设（version + 1），旧版本标记为非最新。
"""

from typing import Any

from loguru import logger
from sqlalchemy import select

from app.agents.base import AgentContext, AgentResult, BaseAgent
from app.models.tables import AgentType, Evidence, FeedbackRecord, FeedbackType, Hypothesis
from app.services.event_bus import TaskEvent, emit_event


# 反馈类型到 prompt 调整策略的映射
FEEDBACK_PROMPTS: dict[str, str] = {
    FeedbackType.MORE_GEOLOGICAL.value: (
        "请强化地质机制分析，重点补充：\n"
        "1. 成藏条件（烃源岩、储层、盖层、圈闭、运移、保存）的详细论证\n"
        "2. 储层发育的地质主控因素\n"
        "3. 构造演化对储层物性的控制\n"
        "4. 沉积环境与成岩作用的影响"
    ),
    FeedbackType.MORE_ENGINEERING.value: (
        "请强化工程验证方案，重点补充：\n"
        "1. 具体可执行的验证实验设计\n"
        "2. 数据采集需求（井位、测井、地震）\n"
        "3. 技术路线与实施步骤\n"
        "4. 风险评估与应对措施"
    ),
    FeedbackType.INCREASE_NOVELTY.value: (
        "请提高创新性，重点补充：\n"
        "1. 引入跨学科方法（如机器学习、图神经网络、贝叶斯推断）\n"
        "2. 提出新颖的研究视角或假设\n"
        "3. 与现有方法的差异化对比\n"
        "4. 潜在的突破性发现"
    ),
    FeedbackType.ADD_REFERENCES.value: (
        "请补充参考文献，重点：\n"
        "1. 从证据链中提取更多真实引用\n"
        "2. 为每个论点绑定具体文献来源\n"
        "3. 确保引用的准确性和完整性\n"
        "4. 禁止虚构引用，只使用证据中出现的文献"
    ),
    FeedbackType.REDESIGN_EXPERIMENT.value: (
        "请重新设计实验，重点：\n"
        "1. 重新设计 Baselines（至少 3 种对比方法）\n"
        "2. 重新设计 Metrics（F1/RMSE/IOU 等）\n"
        "3. 明确验证路径和数据需求\n"
        "4. 提供可复现的实验步骤"
    ),
}


class HumanFeedbackAgent(BaseAgent):
    """人在回路反馈 Agent。"""

    agent_type = AgentType.HUMAN_FEEDBACK
    display_name = "人在回路 Agent"

    async def run(self) -> AgentResult:
        """执行反馈迭代。

        预期 context.upstream_results 中包含:
        - feedback_type: 反馈类型
        - user_comment: 用户附加评论
        """
        feedback_type = self.context.upstream_results.get("feedback_type", "")
        user_comment = self.context.upstream_results.get("user_comment", "")

        if not feedback_type:
            return AgentResult(
                agent_type=self.agent_type.value,
                status="failed",
                error="缺少反馈类型",
                summary="反馈迭代失败：未指定反馈类型",
            )

        # 加载最新假设
        latest_hypothesis = await self._load_latest_hypothesis()
        if not latest_hypothesis:
            return AgentResult(
                agent_type=self.agent_type.value,
                status="failed",
                error="无最新假设可迭代",
                summary="反馈迭代失败：无最新假设",
            )

        await emit_event(
            TaskEvent(
                event="agent_progress",
                task_id=self.task.id,
                agent_type=self.agent_type.value,
                message=f"正在根据反馈「{feedback_type}」迭代假设 v{latest_hypothesis.version} → v{latest_hypothesis.version + 1}...",
            )
        )

        # 收集证据
        evidence_list = await self._collect_evidence()

        # 根据反馈类型生成新假设
        new_hypothesis_data = await self._generate_iterated_hypothesis(
            latest_hypothesis, evidence_list, feedback_type, user_comment
        )

        # 标记旧版本为非最新
        latest_hypothesis.is_latest = False
        self.db.add(latest_hypothesis)

        # 保存新版本
        new_version = latest_hypothesis.version + 1
        new_hypothesis = self._create_new_hypothesis(
            latest_hypothesis, new_hypothesis_data, new_version
        )
        self.db.add(new_hypothesis)
        self.db.commit()

        return AgentResult(
            agent_type=self.agent_type.value,
            status="success",
            output={
                "old_version": latest_hypothesis.version,
                "new_version": new_version,
                "new_hypothesis_id": new_hypothesis.id,
                "feedback_type": feedback_type,
                "title": new_hypothesis.title,
            },
            summary=f"假设迭代 v{latest_hypothesis.version} → v{new_version}（反馈: {feedback_type}）",
        )

    async def _load_latest_hypothesis(self) -> Hypothesis | None:
        """加载最新假设。"""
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

    async def _collect_evidence(self) -> list[Evidence]:
        """收集任务证据。"""
        stmt = (
            select(Evidence)
            .where(Evidence.task_id == self.task.id)
            .order_by(Evidence.created_at.asc())
        )
        return list(self.db.execute(stmt).scalars().all())

    async def _generate_iterated_hypothesis(
        self,
        old_hypothesis: Hypothesis,
        evidence_list: list[Evidence],
        feedback_type: str,
        user_comment: str,
    ) -> dict[str, Any]:
        """根据反馈类型调用 Qwen 生成迭代后的假设。"""
        # 获取反馈调整策略
        adjustment = FEEDBACK_PROMPTS.get(feedback_type, "请根据用户反馈优化假设。")

        # 构建旧假设摘要
        old_summary = (
            f"标题: {old_hypothesis.title}\n"
            f"Problem Statement: {old_hypothesis.problem_statement[:500]}\n"
            f"Rationale: {old_hypothesis.rationale[:500]}\n"
            f"Methods: {old_hypothesis.methods[:500]}\n"
            f"Experiments: {old_hypothesis.experiments[:500]}\n"
        )

        # 构建证据摘要
        evidence_text = "\n".join(
            f"- [{ev.evidence_type}] {ev.content[:200]}"
            for ev in evidence_list[:10]
        )

        prompt = (
            f"研究问题：{self.context.research_question}\n"
            f"研究方向：{self.context.direction}\n\n"
            f"用户反馈类型：{feedback_type}\n"
            f"用户附加意见：{user_comment or '（无）'}\n\n"
            f"调整要求：\n{adjustment}\n\n"
            f"当前假设（v{old_hypothesis.version}）：\n{old_summary}\n\n"
            f"可用证据：\n{evidence_text}\n\n"
            "请基于上述信息，生成优化后的假设。输出 JSON 格式，包含以下字段：\n"
            '{"title": "假设标题", "problem_statement": "...", "rationale": "...", '
            '"technical_details": "...", "datasets": "...", "source": "...", '
            '"target": "...", "paper_title": "...", "paper_abstract": "...", '
            '"methods": "...", "experiments": "...", "results": "..."}\n'
            "参考文献只允许从证据中引用，禁止虚构。"
        )

        await emit_event(
            TaskEvent(
                event="agent_progress",
                task_id=self.task.id,
                agent_type=self.agent_type.value,
                message="正在调用 Qwen 生成迭代假设...",
            )
        )

        result = await self.qwen.chat_json(
            prompt,
            system="你是油气勘探科研假设优化专家。请根据用户反馈迭代优化科学假设，确保内容专业、有据可依。",
        )

        return result

    def _create_new_hypothesis(
        self,
        old_hypothesis: Hypothesis,
        new_data: dict[str, Any],
        version: int,
    ) -> Hypothesis:
        """创建新版本假设。"""
        # 复用 HypothesisGeneratorAgent 的类型转换方法
        from app.agents.hypothesis_generator import HypothesisGeneratorAgent

        to_text = HypothesisGeneratorAgent._to_text

        # 从旧假设继承未更新的字段，用新数据覆盖
        # Qwen 可能返回 list/dict，需转换为 Text 兼容的字符串
        return Hypothesis(
            task_id=self.task.id,
            title=to_text(new_data.get("title", old_hypothesis.title)),
            version=version,
            is_latest=True,
            problem_statement=to_text(new_data.get("problem_statement", old_hypothesis.problem_statement)),
            rationale=to_text(new_data.get("rationale", old_hypothesis.rationale)),
            technical_details=to_text(new_data.get("technical_details", old_hypothesis.technical_details)),
            datasets=to_text(new_data.get("datasets", old_hypothesis.datasets)),
            source=to_text(new_data.get("source", old_hypothesis.source)),
            target=to_text(new_data.get("target", old_hypothesis.target)),
            paper_title=to_text(new_data.get("paper_title", old_hypothesis.paper_title)),
            paper_abstract=to_text(new_data.get("paper_abstract", old_hypothesis.paper_abstract)),
            methods=to_text(new_data.get("methods", old_hypothesis.methods)),
            experiments=to_text(new_data.get("experiments", old_hypothesis.experiments)),
            results=to_text(new_data.get("results", old_hypothesis.results)),
            references=old_hypothesis.references,  # 参考文献从旧版本继承（已在生成时验证）
            scores=old_hypothesis.scores,  # 评分待第 3 阶段重新计算
        )
