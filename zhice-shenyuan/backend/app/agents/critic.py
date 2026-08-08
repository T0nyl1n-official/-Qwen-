"""批判审稿 Agent。

对最新假设进行批判性审查，聚焦三个维度：
1. 自洽性 (self-consistency)：假设内部逻辑、事实-推理链条是否一致
2. 虚构引用 (fictional references)：通过 RAG citation_checker 校验参考文献真实性
3. 可验证性 (verifiability)：假设是否可被实验/数据验证

输出批判审查报告（issues + suggestions），并将报告作为证据
(evidence_type="批判审查") 保存到 Evidence 表。
"""

from typing import Any

from loguru import logger
from sqlalchemy import select

from app.agents.base import AgentContext, AgentResult, BaseAgent
from app.models.tables import AgentType, Evidence, Hypothesis
from app.rag.citation_checker import CitationCheckResult, check_citations
from app.services.event_bus import TaskEvent, emit_event


class CriticAgent(BaseAgent):
    """批判审稿 Agent。"""

    agent_type = AgentType.CRITIC
    display_name = "批判审稿 Agent"

    async def run(self) -> AgentResult:
        hypothesis = await self._load_latest_hypothesis()
        if not hypothesis:
            return AgentResult(
                agent_type=self.agent_type.value,
                status="failed",
                error="无最新假设可审查",
                summary="批判审稿失败：未找到最新假设",
            )

        await emit_event(
            TaskEvent(
                event="agent_progress",
                task_id=self.task.id,
                agent_type=self.agent_type.value,
                message=f"正在审查假设: {hypothesis.title}（v{hypothesis.version}）",
            )
        )

        # 1. RAG 引用校验
        citation_result = check_citations(hypothesis.references or [], self.db)

        # 2. Qwen 批判审查
        critique = await self._generate_critique(hypothesis, citation_result)

        # 3. 组装报告
        report = self._build_report(hypothesis, citation_result, critique)

        # 4. 保存为证据
        evidence = Evidence(
            task_id=self.task.id,
            evidence_type="批判审查",
            content=report["content"],
            source_title=f"批判审稿 Agent 审查报告（假设 v{hypothesis.version}）",
            confidence=report["confidence"],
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
                "citation_check": {
                    "total": citation_result.total,
                    "verified": citation_result.verified,
                    "suspicious": citation_result.suspicious,
                },
                "issues": report["issues"],
                "suggestions": report["suggestions"],
                "conclusion": report["conclusion"],
            },
            summary=(
                f"批判审查完成：发现 {len(report['issues'])} 个问题，"
                f"引用可疑 {citation_result.suspicious}/{citation_result.total}"
            ),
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

    async def _generate_critique(
        self, hypothesis: Hypothesis, citation_result: CitationCheckResult
    ) -> dict[str, Any]:
        """调用 Qwen 进行批判审查。"""
        if self.qwen.is_mock:
            return self._mock_critique()

        suspicious_refs = [
            d for d in citation_result.details if d["status"] != "verified"
        ]

        prompt = (
            "你是严格的油气勘探科研审稿人。请对以下科学假设进行批判性审查，"
            "聚焦三个维度：自洽性（内部逻辑是否一致）、可验证性（是否能被实验/数据验证）、"
            "引用真实性（参考文献是否可疑）。\n\n"
            f"假设标题：{hypothesis.title}\n"
            f"Problem Statement：{hypothesis.problem_statement}\n"
            f"Rationale：{hypothesis.rationale}\n"
            f"Technical Details：{hypothesis.technical_details}\n"
            f"Methods：{hypothesis.methods}\n"
            f"Experiments：{hypothesis.experiments}\n"
            f"Results：{hypothesis.results}\n\n"
            f"引用校验结果：总计 {citation_result.total}，"
            f"已验证 {citation_result.verified}，可疑 {citation_result.suspicious}\n"
            f"可疑引用：{suspicious_refs}\n\n"
            "请严格返回 JSON：\n"
            "{\n"
            '  "self_consistency": {"score": 0-100, "issues": ["..."]},\n'
            '  "verifiability": {"score": 0-100, "issues": ["..."]},\n'
            '  "reference_issues": ["..."],\n'
            '  "overall_issues": ["..."],\n'
            '  "suggestions": ["..."],\n'
            '  "conclusion": "整体评价"\n'
            "}"
        )

        await emit_event(
            TaskEvent(
                event="agent_progress",
                task_id=self.task.id,
                agent_type=self.agent_type.value,
                message="正在调用 Qwen 进行批判审查...",
            )
        )

        result = await self.qwen.chat_json(
            prompt,
            system="你是严格的科研审稿专家，善于发现假设中的逻辑漏洞与不可验证之处。",
        )
        if result.get("parse_error"):
            logger.warning("批判审查 JSON 解析失败，使用原始文本作为结论")
            result["conclusion"] = result.get("raw_text", "（审查结果解析失败）")
        return result

    def _build_report(
        self,
        hypothesis: Hypothesis,
        citation_result: CitationCheckResult,
        critique: dict[str, Any],
    ) -> dict[str, Any]:
        issues: list[str] = []
        suggestions: list[str] = []

        # 引用问题
        suspicious = [d for d in citation_result.details if d["status"] != "verified"]
        for s in suspicious:
            issues.append(
                f"可疑引用：{s.get('title', '未知')}（匹配方式: {s.get('match_method')}）"
            )
        if suspicious:
            suggestions.append("请核实或移除可疑参考文献，确保所有引用来自真实来源。")

        # Qwen 审查问题
        issues.extend(critique.get("overall_issues", []) or [])
        issues.extend(critique.get("self_consistency", {}).get("issues", []) or [])
        issues.extend(critique.get("verifiability", {}).get("issues", []) or [])
        issues.extend(critique.get("reference_issues", []) or [])
        suggestions.extend(critique.get("suggestions", []) or [])

        conclusion = critique.get("conclusion", "（无总结）")

        content = (
            f"# 批判审查报告\n\n"
            f"## 审查对象\n{hypothesis.title}（v{hypothesis.version}）\n\n"
            f"## 引用校验\n总计 {citation_result.total}，"
            f"已验证 {citation_result.verified}，可疑 {citation_result.suspicious}\n\n"
            f"## 发现的问题\n"
            + ("\n".join(f"- {i}" for i in issues) if issues else "- 暂未发现明显问题")
            + f"\n\n## 改进建议\n"
            + ("\n".join(f"- {s}" for s in suggestions) if suggestions else "- 暂无")
            + f"\n\n## 结论\n{conclusion}"
        )

        # 综合置信度
        sc_score = critique.get("self_consistency", {}).get("score", 70)
        vf_score = critique.get("verifiability", {}).get("score", 70)
        try:
            sc_score = float(sc_score)
            vf_score = float(vf_score)
        except (TypeError, ValueError):
            sc_score = vf_score = 70.0
        ref_ratio = (
            citation_result.verified / citation_result.total
            if citation_result.total > 0
            else 0.8
        )
        confidence = round((sc_score + vf_score) / 200 * 0.6 + ref_ratio * 0.4, 2)

        return {
            "content": content,
            "issues": issues,
            "suggestions": suggestions,
            "conclusion": conclusion,
            "confidence": max(0.0, min(1.0, confidence)),
        }

    def _mock_critique(self) -> dict[str, Any]:
        return {
            "self_consistency": {
                "score": 78,
                "issues": [
                    "Rationale 中由断裂密度推导至甜点区的环节缺少定量阈值支撑",
                    "Results 中 F1=0.78 与基线对比仅基于 5 口井，样本偏少",
                ],
            },
            "verifiability": {
                "score": 72,
                "issues": [
                    "未明确 FMI 成像测井数据的可获得性，影响裂缝量化验证",
                    "贝叶斯先验来源未说明，存在主观性",
                ],
            },
            "reference_issues": [
                "部分引用未提供 DOI，难以溯源",
            ],
            "overall_issues": [
                "假设创新性集中在多因素耦合，但单一因素贡献的解耦实验缺失",
                "验证路径依赖外部井数据，外部数据获取风险未评估",
            ],
            "suggestions": [
                "补充断裂密度的定量阈值与统计显著性检验",
                "增加消融实验，解耦断裂/热液/溶蚀三因素贡献",
                "明确贝叶斯先验依据，或改用数据驱动先验",
                "补充外部验证井的可获得性说明与替代方案",
            ],
            "conclusion": (
                "假设具备一定创新性与数据支撑，但自洽性与可验证性仍有提升空间，"
                "建议补充定量阈值、消融实验与数据可获得性说明后重新审查。"
            ),
        }
