"""报告生成 Agent。

将最新假设整理为标准《科学假设与研究计划》Markdown 报告，
严格包含比赛要求的 12 个字段，并保存到 Report 表。
"""

import json
from datetime import datetime, timezone
from typing import Any

from loguru import logger
from sqlalchemy import select

from app.agents.base import AgentContext, AgentResult, BaseAgent
from app.models.tables import AgentType, Hypothesis, Report
from app.services.event_bus import TaskEvent, emit_event


class ReportWriterAgent(BaseAgent):
    """报告生成 Agent。"""

    agent_type = AgentType.REPORT_WRITER
    display_name = "报告生成 Agent"

    async def run(self) -> AgentResult:
        # 获取最新假设
        hypothesis = await self._get_latest_hypothesis()
        if not hypothesis:
            return AgentResult(
                agent_type=self.agent_type.value,
                status="failed",
                error="未找到假设记录，无法生成报告",
            )

        # 调用 Qwen 生成 Markdown 报告
        markdown = await self._generate_markdown(hypothesis)

        # 保存到 Report 表
        report = await self._save_report(hypothesis, markdown)

        return AgentResult(
            agent_type=self.agent_type.value,
            status="success",
            output={
                "report_id": report.id,
                "hypothesis_id": hypothesis.id,
                "version": report.version,
                "markdown_length": len(markdown),
            },
            summary=f"生成研究报告 v{report.version}（{len(markdown)} 字符）",
        )

    async def _get_latest_hypothesis(self) -> Hypothesis | None:
        """获取任务的最新假设。"""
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

    async def _generate_markdown(self, hypothesis: Hypothesis) -> str:
        """调用 Qwen 生成标准 Markdown 报告。"""
        # 构建报告上下文
        references_md = "\n".join(
            f"{i+1}. {ref.get('authors', [])} ({ref.get('year', '')}). "
            f"{ref.get('title', '')}. {ref.get('journal', '')}."
            f"{(' DOI: ' + ref['doi']) if ref.get('doi') else ''}"
            for i, ref in enumerate(hypothesis.references or [])
        )

        prompt = (
            "请将以下科学假设整理为标准《科学假设与研究计划》Markdown 报告，"
            "严格包含以下 12 个字段（用 ## 二级标题分隔）：\n"
            "Problem Statement / Rationale / Technical Details / Datasets / Source / Target / "
            "Paper Title / Paper Abstract / Methods / Experiments / Results / References\n\n"
            f"假设标题：{hypothesis.title}\n"
            f"Problem Statement：{hypothesis.problem_statement}\n"
            f"Rationale：{hypothesis.rationale}\n"
            f"Technical Details：{hypothesis.technical_details}\n"
            f"Datasets：{hypothesis.datasets}\n"
            f"Source：{hypothesis.source}\n"
            f"Target：{hypothesis.target}\n"
            f"Paper Title：{hypothesis.paper_title}\n"
            f"Paper Abstract：{hypothesis.paper_abstract}\n"
            f"Methods：{hypothesis.methods}\n"
            f"Experiments：{hypothesis.experiments}\n"
            f"Results：{hypothesis.results}\n"
            f"References：\n{references_md}\n\n"
            "输出格式：完整的 Markdown 文档，开头为 # 标题。"
        )

        await emit_event(
            TaskEvent(
                event="agent_progress",
                task_id=self.task.id,
                agent_type=self.agent_type.value,
                message="正在调用 Qwen 生成研究报告...",
            )
        )

        markdown = await self.qwen.chat(prompt, system="你是科研报告写作专家。")

        # 若 Qwen 返回过短，用模板兜底
        if len(markdown) < 200:
            markdown = self._build_template_markdown(hypothesis, references_md)

        return markdown

    def _build_template_markdown(
        self, hypothesis: Hypothesis, references_md: str
    ) -> str:
        """用模板构建 Markdown 报告（兜底）。"""
        return f"""# {hypothesis.paper_title or hypothesis.title}

> 版本 v{hypothesis.version} | 生成时间 {datetime.now().strftime('%Y-%m-%d %H:%M')}

## Problem Statement

{hypothesis.problem_statement}

## Rationale

{hypothesis.rationale}

## Technical Details

{hypothesis.technical_details}

## Datasets

{hypothesis.datasets}

## Source

{hypothesis.source}

## Target

{hypothesis.target}

## Paper Title

{hypothesis.paper_title}

## Paper Abstract

{hypothesis.paper_abstract}

## Methods

{hypothesis.methods}

## Experiments

{hypothesis.experiments}

## Results

{hypothesis.results}

## References

{references_md or '（暂无参考文献）'}
"""

    async def _save_report(
        self, hypothesis: Hypothesis, markdown: str
    ) -> Report:
        """保存报告到数据库。"""
        # 检查是否已有报告
        stmt = select(Report).where(Report.task_id == self.task.id)
        existing = self.db.execute(stmt).scalar_one_or_none()

        full_json = {
            "hypothesis_id": hypothesis.id,
            "title": hypothesis.title,
            "problem_statement": hypothesis.problem_statement,
            "rationale": hypothesis.rationale,
            "technical_details": hypothesis.technical_details,
            "datasets": hypothesis.datasets,
            "source": hypothesis.source,
            "target": hypothesis.target,
            "paper_title": hypothesis.paper_title,
            "paper_abstract": hypothesis.paper_abstract,
            "methods": hypothesis.methods,
            "experiments": hypothesis.experiments,
            "results": hypothesis.results,
            "references": hypothesis.references,
        }

        if existing:
            existing.hypothesis_id = hypothesis.id
            existing.markdown_content = markdown
            existing.full_json = full_json
            existing.version += 1
            self.db.add(existing)
            self.db.commit()
            self.db.refresh(existing)
            logger.info(f"更新报告 v{existing.version} | task={self.task.id}")
            return existing

        report = Report(
            task_id=self.task.id,
            hypothesis_id=hypothesis.id,
            markdown_content=markdown,
            full_json=full_json,
            version=1,
        )
        self.db.add(report)
        self.db.commit()
        self.db.refresh(report)
        logger.info(f"生成报告 v1 | task={self.task.id} | id={report.id}")
        return report
