"""假设评分服务。

4 维度评分（0-100）：
- novelty 创新性 (权重 30%)
- verifiability 可验证性 (权重 25%)
- evidence_strength 证据强度 (权重 25%)
- application_potential 应用潜力 (权重 20%)

overall = 加权平均。

Mock 模式返回预设评分；真实模式调用 Qwen 基于假设内容与证据进行评估。
评分结果写回 Hypothesis.scores。
"""

from typing import Any

from loguru import logger
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import Evidence, Hypothesis
from app.services.qwen_client import get_qwen_client


# 权重
WEIGHTS: dict[str, float] = {
    "novelty": 0.30,
    "verifiability": 0.25,
    "evidence_strength": 0.25,
    "application_potential": 0.20,
}


class Scorer:
    """假设评分器。"""

    def __init__(self) -> None:
        self.qwen = get_qwen_client()

    async def score(
        self, hypothesis: Hypothesis, db: Session
    ) -> dict[str, Any]:
        """对假设进行 4 维度评分。

        Args:
            hypothesis: 待评分假设
            db: 数据库会话

        Returns:
            {novelty, verifiability, evidence_strength, application_potential, overall}
        """
        # Mock 模式：返回预设评分
        if self.qwen.is_mock:
            scores = self._mock_scores()
        else:
            evidence_list = self._collect_evidence(hypothesis, db)
            scores = await self._evaluate(hypothesis, evidence_list)

        # 统一为 0-100 数值
        scores = self._normalize(scores)
        scores["overall"] = self._weighted_overall(scores)

        # 写回假设
        try:
            hypothesis.scores = scores
            db.add(hypothesis)
            db.commit()
        except Exception as e:
            logger.warning(f"评分写回假设失败: {e}")

        logger.info(
            f"假设评分完成 | hypothesis={hypothesis.id} | overall={scores['overall']}"
        )
        return scores

    def _collect_evidence(
        self, hypothesis: Hypothesis, db: Session
    ) -> list[Evidence]:
        stmt = (
            select(Evidence)
            .where(Evidence.task_id == hypothesis.task_id)
            .order_by(Evidence.created_at.asc())
        )
        return list(db.execute(stmt).scalars().all())

    async def _evaluate(
        self, hypothesis: Hypothesis, evidence_list: list[Evidence]
    ) -> dict[str, Any]:
        evidence_text = "\n".join(
            f"- [{e.evidence_type}] {e.content[:200]}"
            for e in evidence_list[:15]
        )
        prompt = (
            "你是油气勘探科研评价专家。请对以下假设按 4 个维度打分（0-100），"
            "并给出简短理由。\n"
            "1. novelty 创新性：方法/视角的新颖程度\n"
            "2. verifiability 可验证性：能否被实验/数据验证\n"
            "3. evidence_strength 证据强度：证据的充分性与可靠性\n"
            "4. application_potential 应用潜力：勘探应用价值\n\n"
            f"假设标题：{hypothesis.title}\n"
            f"Problem Statement：{hypothesis.problem_statement}\n"
            f"Rationale：{hypothesis.rationale}\n"
            f"Methods：{hypothesis.methods}\n"
            f"Experiments：{hypothesis.experiments}\n"
            f"Results：{hypothesis.results}\n\n"
            f"可用证据：\n{evidence_text or '（无）'}\n\n"
            "请严格返回 JSON：\n"
            "{\n"
            '  "novelty": {"score": 0-100, "reason": "..."},\n'
            '  "verifiability": {"score": 0-100, "reason": "..."},\n'
            '  "evidence_strength": {"score": 0-100, "reason": "..."},\n'
            '  "application_potential": {"score": 0-100, "reason": "..."}\n'
            "}"
        )
        result = await self.qwen.chat_json(
            prompt, system="你是严格的科研评审专家，评分需客观、有据。"
        )
        return self._extract_scores(result)

    def _extract_scores(self, data: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for key in WEIGHTS:
            v = data.get(key)
            if isinstance(v, dict):
                out[key] = v.get("score", 70)
                out[f"{key}_reason"] = v.get("reason", "")
            else:
                out[key] = v if isinstance(v, (int, float)) else 70
                out[f"{key}_reason"] = ""
        return out

    def _normalize(self, scores: dict[str, Any]) -> dict[str, Any]:
        norm: dict[str, Any] = {}
        for key in WEIGHTS:
            val = scores.get(key, 70)
            try:
                val = float(val)
            except (TypeError, ValueError):
                val = 70.0
            norm[key] = max(0.0, min(100.0, val))
            reason = scores.get(f"{key}_reason", "")
            if reason:
                norm[f"{key}_reason"] = reason
        return norm

    def _weighted_overall(self, scores: dict[str, Any]) -> float:
        total = sum(scores[k] * w for k, w in WEIGHTS.items())
        return round(total, 2)

    def _mock_scores(self) -> dict[str, Any]:
        return {
            "novelty": 82,
            "novelty_reason": "多因素耦合视角具有创新性，但单一因素解耦不足",
            "verifiability": 74,
            "verifiability_reason": "验证路径清晰，但外部井可获得性未明确",
            "evidence_strength": 78,
            "evidence_strength_reason": "多源证据一致，但样本量偏少",
            "application_potential": 80,
            "application_potential_reason": "对甜点区预测有较高应用价值",
        }


# ===== 单例 =====
_scorer: Scorer | None = None


def get_scorer() -> Scorer:
    """获取 Scorer 单例。"""
    global _scorer
    if _scorer is None:
        _scorer = Scorer()
    return _scorer
