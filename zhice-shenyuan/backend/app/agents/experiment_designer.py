"""实验设计 Agent。

基于最新假设设计可执行的验证实验，输出：
- baselines: 对比方法列表
- metrics: 评价指标（F1 / RMSE / IOU / AUC 等）
- validation_path: 验证路径

调用 Qwen chat_json 获取结构化实验设计，保存为证据
(evidence_type="实验设计")。
"""

from typing import Any

from loguru import logger
from sqlalchemy import select

from app.agents.base import AgentContext, AgentResult, BaseAgent
from app.models.tables import AgentType, Evidence, Hypothesis
from app.services.event_bus import TaskEvent, emit_event


class ExperimentDesignerAgent(BaseAgent):
    """实验设计 Agent。"""

    agent_type = AgentType.EXPERIMENT_DESIGNER
    display_name = "实验设计 Agent"

    async def run(self) -> AgentResult:
        hypothesis = await self._load_latest_hypothesis()
        if not hypothesis:
            return AgentResult(
                agent_type=self.agent_type.value,
                status="failed",
                error="无最新假设，无法设计实验",
                summary="实验设计失败：未找到最新假设",
            )

        await emit_event(
            TaskEvent(
                event="agent_progress",
                task_id=self.task.id,
                agent_type=self.agent_type.value,
                message=f"正在为假设设计验证实验: {hypothesis.title}",
            )
        )

        design = await self._design_experiment(hypothesis)
        design = self._validate(design)

        content = self._build_content(hypothesis, design)
        evidence = Evidence(
            task_id=self.task.id,
            evidence_type="实验设计",
            content=content,
            source_title=f"实验设计 Agent 方案（假设 v{hypothesis.version}）",
            confidence=0.85,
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
                "baselines": design["baselines"],
                "metrics": design["metrics"],
                "validation_path": design["validation_path"],
                "experiment_steps": design.get("experiment_steps", []),
            },
            summary=(
                f"实验设计完成：{len(design['baselines'])} 个基线，"
                f"{len(design['metrics'])} 个指标"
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

    async def _design_experiment(self, hypothesis: Hypothesis) -> dict[str, Any]:
        if self.qwen.is_mock:
            return self._mock_design()

        prompt = (
            "你是油气勘探实验设计专家。基于以下科学假设，设计可执行的验证实验。\n\n"
            f"假设标题：{hypothesis.title}\n"
            f"Problem Statement：{hypothesis.problem_statement}\n"
            f"Technical Details：{hypothesis.technical_details}\n"
            f"Methods：{hypothesis.methods}\n"
            f"Experiments（已有初步设计）：{hypothesis.experiments}\n"
            f"Target：{hypothesis.target}\n\n"
            "请严格返回 JSON：\n"
            "{\n"
            '  "baselines": [{"name": "方法名", "description": "原理与实现简述"}],\n'
            '  "metrics": [{"name": "F1/RMSE/IOU/AUC等", "description": "定义", "target": "目标值"}],\n'
            '  "validation_path": "验证路径（如留一井交叉验证+外部测试井）",\n'
            '  "data_requirements": "数据需求",\n'
            '  "experiment_steps": ["步骤1", "步骤2"]\n'
            "}"
        )

        await emit_event(
            TaskEvent(
                event="agent_progress",
                task_id=self.task.id,
                agent_type=self.agent_type.value,
                message="正在调用 Qwen 设计验证实验...",
            )
        )

        result = await self.qwen.chat_json(
            prompt, system="你是严谨的实验设计专家，输出必须可执行、可复现。"
        )
        if result.get("parse_error"):
            logger.warning("实验设计 JSON 解析失败，使用兜底设计")
            return self._mock_design()
        return result

    def _validate(self, design: dict[str, Any]) -> dict[str, Any]:
        """补全缺失字段。"""
        if not isinstance(design.get("baselines"), list) or not design["baselines"]:
            design["baselines"] = [{"name": "B1", "description": "待补充基线方法"}]
        if not isinstance(design.get("metrics"), list) or not design["metrics"]:
            design["metrics"] = [
                {"name": "F1", "description": "甜点区二分类 F1", "target": "≥0.75"}
            ]
        if not design.get("validation_path"):
            design["validation_path"] = "留一井交叉验证 + 外部验证井测试"
        design.setdefault("experiment_steps", [])
        design.setdefault("data_requirements", "")
        return design

    def _build_content(
        self, hypothesis: Hypothesis, design: dict[str, Any]
    ) -> str:
        baselines_md = "\n".join(
            f"- {b.get('name', '')}：{b.get('description', '')}"
            for b in design["baselines"]
        )
        metrics_md = "\n".join(
            f"- {m.get('name', '')}：{m.get('description', '')}"
            f"（目标: {m.get('target', '待定')}）"
            for m in design["metrics"]
        )
        steps_md = "\n".join(
            f"{i + 1}. {s}" for i, s in enumerate(design.get("experiment_steps", []))
        )
        return (
            f"# 验证实验设计方案\n\n"
            f"## 对应假设\n{hypothesis.title}（v{hypothesis.version}）\n\n"
            f"## Baselines\n{baselines_md}\n\n"
            f"## Metrics\n{metrics_md}\n\n"
            f"## 验证路径\n{design['validation_path']}\n\n"
            f"## 数据需求\n{design.get('data_requirements', '（待补充）')}\n\n"
            f"## 实施步骤\n{steps_md or '（待补充）'}"
        )

    def _mock_design(self) -> dict[str, Any]:
        return {
            "baselines": [
                {"name": "B1-单一地震属性阈值法", "description": "相干体 < 0.3 识别裂缝带"},
                {"name": "B2-传统测井解释", "description": "多矿物模型反演，无机器学习"},
                {"name": "B3-单一随机森林", "description": "仅用测井曲线，无耦合建模"},
            ],
            "metrics": [
                {"name": "F1", "description": "甜点区二分类 F1-Score", "target": "≥0.75"},
                {"name": "RMSE", "description": "孔隙度回归均方根误差", "target": "≤1.5%"},
                {"name": "IOU", "description": "预测区与试油区交并比", "target": "≥0.6"},
                {"name": "AUC-ROC", "description": "产能等级分类 AUC", "target": "≥0.85"},
            ],
            "validation_path": "5 口井留一交叉验证 + 2 口外部验证井测试",
            "data_requirements": (
                "测井曲线（GR/RT/AC/CNL/DEN）、三维地震属性体、"
                "FMI 成像测井、试油试采数据"
            ),
            "experiment_steps": [
                "数据预处理：测井曲线标准化、地震属性提取与归一化",
                "裂缝识别：相干体+曲率属性，GNN 学习裂缝网络拓扑",
                "储层参数反演：多矿物模型反演孔隙度、渗透率、饱和度",
                "耦合建模：构建断裂-热液-溶蚀三因素耦合图",
                "贝叶斯融合：先验+证据更新，输出甜点区概率图",
                "验证：留一井交叉验证 + 外部井测试，计算 F1/RMSE/IOU/AUC",
                "消融实验：分别移除断裂/热液/溶蚀因素，量化各因素贡献",
            ],
        }
