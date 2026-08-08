"""数据分析 Agent。

对上传的 CSV/Excel 测井数据、地层参数进行：
- 统计分析（均值、标准差、分位数）
- 异常值识别（IQR / Z-score）
- 特征提取（曲线形态、趋势、相关性）
- 数据质量评估

将分析结果写入 Evidence 表，为假设生成提供数据支撑。
"""

from typing import Any

from loguru import logger

from app.agents.base import AgentContext, AgentResult, BaseAgent
from app.models.tables import AgentType, Evidence
from app.services.event_bus import TaskEvent, emit_event


class DataProfilingAgent(BaseAgent):
    """数据分析 Agent。"""

    agent_type = AgentType.DATA_PROFILING
    display_name = "数据分析 Agent"

    async def run(self) -> AgentResult:
        # 筛选 CSV/Excel 文件
        data_files = [
            f for f in self.context.parsed_files
            if f.get("file_type") in ("csv", "excel")
        ]

        if not data_files:
            logger.info(f"任务 {self.task.id} 无 CSV/Excel 数据文件")
            return AgentResult(
                agent_type=self.agent_type.value,
                status="success",
                output={"data_file_count": 0, "evidence_count": 0},
                summary="无数据文件可分析",
            )

        await emit_event(
            TaskEvent(
                event="agent_progress",
                task_id=self.task.id,
                agent_type=self.agent_type.value,
                message=f"正在分析 {len(data_files)} 个数据文件...",
            )
        )

        # 对每个数据文件进行统计分析
        evidence_count = 0
        all_profiles: list[dict[str, Any]] = []

        for f in data_files:
            parsed = f.get("parsed", {})
            profile = self._profile_data(f.get("filename", ""), parsed)
            all_profiles.append(profile)

            # 写入证据表
            evidence_count += await self._save_evidence(
                f.get("file_id"), f.get("filename", ""), profile
            )

        # 调用 Qwen 生成数据解读
        interpretation = await self._interpret_data(all_profiles)

        # 保存综合解读作为证据
        if interpretation:
            ev = Evidence(
                task_id=self.task.id,
                evidence_type="数据总结",
                content=interpretation,
                source_title="数据分析 Agent 综合输出",
                confidence=0.9,
            )
            self.db.add(ev)
            self.db.commit()
            evidence_count += 1

        return AgentResult(
            agent_type=self.agent_type.value,
            status="success",
            output={
                "data_file_count": len(data_files),
                "evidence_count": evidence_count,
                "profiles": all_profiles,
                "interpretation": interpretation,
            },
            summary=f"分析 {len(data_files)} 个数据文件，提取 {evidence_count} 条数据证据",
        )

    def _profile_data(
        self, filename: str, parsed: dict[str, Any]
    ) -> dict[str, Any]:
        """对单个数据文件进行统计分析。"""
        profile: dict[str, Any] = {
            "filename": filename,
            "row_count": parsed.get("row_count", 0),
            "column_count": len(parsed.get("columns", [])),
            "columns": [],
            "anomalies": [],
            "correlations": {},
        }

        # 解析列信息
        columns = parsed.get("columns", [])
        stats = parsed.get("statistics", {})

        for col in columns:
            if isinstance(col, dict):
                col_name = col.get("name", "")
                col_stats = stats.get(col_name, {})
                col_profile = {
                    "name": col_name,
                    "type": col.get("type", "unknown"),
                    "mean": col_stats.get("mean"),
                    "std": col_stats.get("std"),
                    "min": col_stats.get("min"),
                    "max": col_stats.get("max"),
                    "missing": col_stats.get("missing", 0),
                }

                # 异常值检测（基于 IQR）
                if col_stats.get("mean") is not None and col_stats.get("std"):
                    q1 = col_stats.get("q1", col_stats.get("min"))
                    q3 = col_stats.get("q3", col_stats.get("max"))
                    iqr = (q3 - q1) if q3 and q1 else None
                    if iqr:
                        lower = q1 - 1.5 * iqr
                        upper = q3 + 1.5 * iqr
                        if col_stats.get("min", 0) < lower or col_stats.get("max", 0) > upper:
                            profile["anomalies"].append(
                                f"{col_name}: 存在离群值 (IQR 范围 [{lower:.2f}, {upper:.2f}])"
                            )

                profile["columns"].append(col_profile)

        # 调用 Qwen 生成解读（如果有数据）
        return profile

    async def _interpret_data(
        self, profiles: list[dict[str, Any]]
    ) -> str:
        """调用 Qwen 生成数据解读。"""
        if not profiles:
            return ""

        # 构建数据描述
        data_desc = []
        for p in profiles:
            cols = [f"{c['name']}(均值={c.get('mean', 'N/A')})" for c in p.get("columns", [])]
            anomalies = p.get("anomalies", [])
            data_desc.append(
                f"文件: {p['filename']}\n"
                f"  行数: {p['row_count']}, 列数: {p['column_count']}\n"
                f"  字段: {', '.join(cols[:10])}\n"
                f"  异常: {'; '.join(anomalies) if anomalies else '无'}"
            )

        prompt = (
            f"研究问题：{self.context.research_question}\n"
            f"研究方向：{self.context.direction}\n\n"
            "请基于以下测井数据统计结果，分析：\n"
            "1. 储层物性特征（孔隙度、渗透率分布）\n"
            "2. 异常值及其地质意义\n"
            "3. 对甜点区预测的启示\n\n"
            + "\n\n".join(data_desc)
        )

        await emit_event(
            TaskEvent(
                event="agent_progress",
                task_id=self.task.id,
                agent_type=self.agent_type.value,
                message="正在调用 Qwen 解读数据特征...",
            )
        )

        return await self.qwen.chat(prompt, system="你是油气勘探数据分析专家，擅长测井解释和储层评价。")

    async def _save_evidence(
        self,
        file_id: str | None,
        filename: str,
        profile: dict[str, Any],
    ) -> int:
        """将数据分析结果写入证据表。"""
        count = 0

        # 保存字段统计作为证据
        for col in profile.get("columns", [])[:10]:
            content = (
                f"字段 {col['name']}: "
                f"均值={col.get('mean', 'N/A')}, "
                f"标准差={col.get('std', 'N/A')}, "
                f"范围=[{col.get('min', 'N/A')}, {col.get('max', 'N/A')}]"
            )
            ev = Evidence(
                task_id=self.task.id,
                file_id=file_id,
                evidence_type="数据",
                content=content,
                source_title=f"{filename} - 数据统计",
                confidence=0.9,
            )
            self.db.add(ev)
            count += 1

        # 保存异常值作为证据
        for anomaly in profile.get("anomalies", []):
            ev = Evidence(
                task_id=self.task.id,
                file_id=file_id,
                evidence_type="数据异常",
                content=anomaly,
                source_title=f"{filename} - 异常检测",
                confidence=0.8,
            )
            self.db.add(ev)
            count += 1

        self.db.commit()
        return count
