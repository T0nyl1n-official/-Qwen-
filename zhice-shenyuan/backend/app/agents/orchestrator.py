"""总控 Agent。

负责：
- 任务拆解：分析研究问题，确定执行计划
- Agent 调度：决定哪些 Agent 需要执行及顺序
- 结果汇总：整合各 Agent 输出，形成任务摘要

Orchestrator 是整个多智能体协作的入口和协调者。
"""

from typing import Any

from loguru import logger

from app.agents.base import AgentContext, AgentResult, BaseAgent
from app.models.tables import AgentType
from app.services.event_bus import TaskEvent, emit_event


class OrchestratorAgent(BaseAgent):
    """总控 Agent。"""

    agent_type = AgentType.ORCHESTRATOR
    display_name = "总控 Agent"

    async def run(self) -> AgentResult:
        # 分析任务输入，制定执行计划
        plan = await self._create_execution_plan()

        # 推送执行计划
        await emit_event(
            TaskEvent(
                event="agent_progress",
                task_id=self.task.id,
                agent_type=self.agent_type.value,
                message=f"执行计划: {' → '.join(plan['steps'])}",
                payload={"plan": plan},
            )
        )

        # 汇总可用资源
        resources = self._analyze_resources()

        return AgentResult(
            agent_type=self.agent_type.value,
            status="success",
            output={
                "plan": plan,
                "resources": resources,
                "research_question": self.context.research_question,
                "direction": self.context.direction,
            },
            summary=f"制定执行计划：{len(plan['steps'])} 步，可用资源 {len(resources['files'])} 个文件",
        )

    async def _create_execution_plan(self) -> dict[str, Any]:
        """分析研究问题，制定多智能体执行计划。"""
        # 统计可用数据
        pdf_count = sum(
            1 for f in self.context.parsed_files if f.get("file_type") == "pdf"
        )
        csv_count = sum(
            1 for f in self.context.parsed_files
            if f.get("file_type") in ("csv", "excel")
        )
        image_count = sum(
            1 for f in self.context.parsed_files if f.get("file_type") == "image"
        )
        text_count = sum(
            1 for f in self.context.parsed_files if f.get("file_type") == "text"
        )

        # 根据数据类型决定执行计划
        steps: list[str] = []

        # 文献挖掘（有 PDF 或文本时执行）
        if pdf_count > 0 or text_count > 0:
            steps.append("文献挖掘")
        else:
            steps.append("文献挖掘(预设)")

        # 数据分析（有 CSV 时执行）
        if csv_count > 0:
            steps.append("数据分析")

        # 地质专家（有上游证据时执行）
        steps.append("地质解释")

        # 假设生成（始终执行）
        steps.append("假设生成")

        # 报告生成（始终执行）
        steps.append("报告生成")

        plan = {
            "steps": steps,
            "data_summary": {
                "pdf": pdf_count,
                "csv": csv_count,
                "image": image_count,
                "text": text_count,
                "total": len(self.context.parsed_files),
            },
            "estimated_agents": len(steps),
        }

        # 调用 Qwen 生成任务理解（可选，增强语义）
        if self.context.research_question:
            understanding = await self._understand_question()
            plan["understanding"] = understanding

        return plan

    async def _understand_question(self) -> str:
        """调用 Qwen 理解研究问题，提取关键要素。"""
        prompt = (
            f"研究问题：{self.context.research_question}\n"
            f"研究方向：{self.context.direction}\n\n"
            "请用 1-2 句话概括该问题的核心目标和关键约束。"
        )

        await emit_event(
            TaskEvent(
                event="agent_progress",
                task_id=self.task.id,
                agent_type=self.agent_type.value,
                message="正在分析研究问题...",
            )
        )

        return await self.qwen.chat(
            prompt,
            system="你是科研任务分析专家，请简洁地概括研究问题的核心。",
        )

    def _analyze_resources(self) -> dict[str, Any]:
        """分析可用资源。"""
        resources: dict[str, Any] = {
            "files": [],
            "file_types": set(),
        }

        for f in self.context.parsed_files:
            resources["files"].append({
                "filename": f.get("filename", ""),
                "file_type": f.get("file_type", ""),
                "file_id": f.get("file_id", ""),
                "parsed": bool(f.get("parsed")),
            })
            resources["file_types"].add(f.get("file_type", "unknown"))

        # set 转 list 以便 JSON 序列化
        resources["file_types"] = list(resources["file_types"])
        return resources
