"""LangGraph 多智能体编排状态机。

定义 StateGraph，将全部 Agent 串联执行：
parse → orchestrator → literature_mining → data_profiling
→ geo_expert → hypothesis_generator → critic → debate
→ experiment_designer → scoring → report_writer

每个节点执行时通过事件总线推送 SSE 事件。
当 LangGraph 不可用时，回退到 _manual_run 中的手动编排。

第 3 阶段新增节点：
hypothesis_generator → critic（批判审稿）
critic → debate（三方辩论）
debate → experiment_designer（实验设计）
experiment_designer → scoring（4 维度评分）
scoring → report_writer
"""

from __future__ import annotations

from typing import Any, TypedDict

from loguru import logger
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents import (
    AgentContext,
    HypothesisGeneratorAgent,
    LiteratureMiningAgent,
    ReportWriterAgent,
    DataProfilingAgent,
    GeoExpertAgent,
    OrchestratorAgent,
    HumanFeedbackAgent,
    CriticAgent,
    DebateAgent,
    ExperimentDesignerAgent,
)
from app.models.db import SessionLocal
from app.models.tables import FileRecord, Hypothesis, Task, TaskStatus
from app.services.event_bus import TaskEvent, emit_event
from app.services.file_parser import load_parsed_result, parse_file
from app.services.scorer import get_scorer
from app.services.task_runner import is_task_cancelled


# ===== 状态定义 =====
class GraphState(TypedDict, total=False):
    """LangGraph 状态。在节点间传递。"""

    task_id: str
    task: Task
    db: Session
    parsed_files: list[dict[str, Any]]
    upstream_results: dict[str, Any]
    research_question: str
    direction: str
    # 各节点输出
    orchestrator_output: dict[str, Any]
    literature_output: dict[str, Any]
    data_output: dict[str, Any]
    geo_output: dict[str, Any]
    hypothesis_output: dict[str, Any]
    # 第 3 阶段节点输出
    critic_output: dict[str, Any]
    debate_output: dict[str, Any]
    experiment_output: dict[str, Any]
    scores_output: dict[str, Any]
    report_output: dict[str, Any]
    error: str | None


# ===== 节点函数 =====
async def parse_node(state: GraphState) -> dict[str, Any]:
    """节点 0：解析所有文件。"""
    task_id = state["task_id"]
    db = state["db"]
    task = state["task"]

    await emit_event(
        TaskEvent(
            event="agent_progress",
            task_id=task_id,
            agent_type=None,
            message="开始解析上传文件",
        )
    )

    parsed_files = await _parse_all_files(task, db)
    logger.info(f"[graph] 文件解析完成: {len(parsed_files)} 个文件")
    return {"parsed_files": parsed_files}


async def literature_mining_node(state: GraphState) -> dict[str, Any]:
    """节点 1：文献挖掘 Agent。"""
    context = _build_context(state)
    agent = LiteratureMiningAgent(context)
    result = await agent.execute()
    state["upstream_results"]["literature_mining"] = result.output
    return {"literature_output": result.output}


async def orchestrator_node(state: GraphState) -> dict[str, Any]:
    """节点：总控 Agent（分析任务、制定执行计划）。"""
    context = _build_context(state)
    agent = OrchestratorAgent(context)
    result = await agent.execute()
    state["upstream_results"]["orchestrator"] = result.output
    return {"orchestrator_output": result.output}


async def data_profiling_node(state: GraphState) -> dict[str, Any]:
    """节点：数据分析 Agent。"""
    context = _build_context(state)
    agent = DataProfilingAgent(context)
    result = await agent.execute()
    state["upstream_results"]["data_profiling"] = result.output
    return {"data_output": result.output}


async def geo_expert_node(state: GraphState) -> dict[str, Any]:
    """节点：地质专家 Agent。"""
    context = _build_context(state)
    agent = GeoExpertAgent(context)
    result = await agent.execute()
    state["upstream_results"]["geo_expert"] = result.output
    return {"geo_output": result.output}


async def hypothesis_generator_node(state: GraphState) -> dict[str, Any]:
    """节点：假设生成 Agent（注入全部上游结果）。"""
    context = _build_context(state)
    # 注入所有上游结果
    context.upstream_results["literature_mining"] = state.get("literature_output", {})
    context.upstream_results["data_profiling"] = state.get("data_output", {})
    context.upstream_results["geo_expert"] = state.get("geo_output", {})
    agent = HypothesisGeneratorAgent(context)
    result = await agent.execute()
    state["upstream_results"]["hypothesis_generator"] = result.output
    return {"hypothesis_output": result.output}


async def report_writer_node(state: GraphState) -> dict[str, Any]:
    """节点：报告生成 Agent（注入全部上游结果）。"""
    context = _build_context(state)
    context.upstream_results["literature_mining"] = state.get("literature_output", {})
    context.upstream_results["data_profiling"] = state.get("data_output", {})
    context.upstream_results["geo_expert"] = state.get("geo_output", {})
    context.upstream_results["hypothesis_generator"] = state.get("hypothesis_output", {})
    context.upstream_results["critic"] = state.get("critic_output", {})
    context.upstream_results["debate"] = state.get("debate_output", {})
    context.upstream_results["experiment_designer"] = state.get("experiment_output", {})
    agent = ReportWriterAgent(context)
    result = await agent.execute()
    return {"report_output": result.output}


# ===== 第 3 阶段节点 =====
async def critic_node(state: GraphState) -> dict[str, Any]:
    """节点：批判审稿 Agent（审查假设自洽性/引用真实性/可验证性）。"""
    context = _build_context(state)
    context.upstream_results["literature_mining"] = state.get("literature_output", {})
    context.upstream_results["data_profiling"] = state.get("data_output", {})
    context.upstream_results["geo_expert"] = state.get("geo_output", {})
    context.upstream_results["hypothesis_generator"] = state.get("hypothesis_output", {})
    agent = CriticAgent(context)
    result = await agent.execute()
    state["upstream_results"]["critic"] = result.output
    return {"critic_output": result.output}


async def debate_node(state: GraphState) -> dict[str, Any]:
    """节点：辩论编排 Agent（支持者/反对者/方法论审查者多轮辩论）。"""
    context = _build_context(state)
    context.upstream_results["hypothesis_generator"] = state.get("hypothesis_output", {})
    context.upstream_results["critic"] = state.get("critic_output", {})
    agent = DebateAgent(context)
    result = await agent.execute()
    state["upstream_results"]["debate"] = result.output
    return {"debate_output": result.output}


async def experiment_designer_node(state: GraphState) -> dict[str, Any]:
    """节点：实验设计 Agent（生成 Baselines/Metrics/验证路径）。"""
    context = _build_context(state)
    context.upstream_results["hypothesis_generator"] = state.get("hypothesis_output", {})
    context.upstream_results["critic"] = state.get("critic_output", {})
    context.upstream_results["debate"] = state.get("debate_output", {})
    agent = ExperimentDesignerAgent(context)
    result = await agent.execute()
    state["upstream_results"]["experiment_designer"] = result.output
    return {"experiment_output": result.output}


async def scoring_node(state: GraphState) -> dict[str, Any]:
    """节点：假设评分（4 维度加权评分，写回 Hypothesis.scores）。"""
    task_id = state["task_id"]
    db = state["db"]

    await emit_event(
        TaskEvent(
            event="agent_progress",
            task_id=task_id,
            agent_type=None,
            message="正在进行假设评分（创新性/可验证性/证据强度/应用潜力）",
        )
    )

    # 加载最新假设
    stmt = (
        select(Hypothesis)
        .where(
            Hypothesis.task_id == task_id,
            Hypothesis.is_latest == True,  # noqa: E712
        )
        .order_by(Hypothesis.version.desc())
        .limit(1)
    )
    hypothesis = db.execute(stmt).scalar_one_or_none()
    if hypothesis is None:
        logger.warning(f"[graph] 未找到待评分假设: task={task_id}")
        return {"scores_output": {}}

    scorer = get_scorer()
    scores = await scorer.score(hypothesis, db)
    logger.info(
        f"[graph] 假设评分完成: task={task_id} | overall={scores.get('overall')}"
    )
    return {"scores_output": scores}


# ===== 辅助函数 =====
def _build_context(state: GraphState) -> AgentContext:
    """从 GraphState 构建 AgentContext。"""
    return AgentContext(
        task=state["task"],
        db=state["db"],
        parsed_files=state.get("parsed_files", []),
        upstream_results=state.get("upstream_results", {}),
        research_question=state.get("research_question", ""),
        direction=state.get("direction", ""),
    )


async def _parse_all_files(task: Task, db: Session) -> list[dict[str, Any]]:
    """解析任务关联的所有文件（与 task_runner 共用逻辑）。"""
    stmt = select(FileRecord).where(FileRecord.project_id == task.project_id)
    files = db.execute(stmt).scalars().all()

    parsed_files: list[dict[str, Any]] = []
    for f in files:
        file_info: dict[str, Any] = {
            "file_id": f.id,
            "filename": f.filename,
            "file_type": f.file_type,
            "stored_path": f.stored_path,
            "parsed": None,
        }
        if f.parsed:
            result = load_parsed_result(f)
            if result is None:
                try:
                    result = await parse_file(f, db)
                except Exception as e:
                    logger.warning(f"重新解析失败 {f.filename}: {e}")
                    result = {}
        else:
            try:
                result = await parse_file(f, db)
            except Exception as e:
                logger.warning(f"解析失败 {f.filename}: {e}")
                result = {"parse_error": str(e)}

        file_info["parsed"] = result
        parsed_files.append(file_info)

    return parsed_files


# ===== 图构建 =====
def build_graph():
    """构建 LangGraph 状态图（Phase 3 冲奖版）。

    流程：parse → orchestrator → literature_mining → data_profiling
         → geo_expert → hypothesis_generator → critic → debate
         → experiment_designer → scoring → report_writer → END

    Returns:
        编译后的 LangGraph 可执行图
    """
    try:
        from langgraph.graph import StateGraph, END

        graph = StateGraph(GraphState)

        # 添加节点（Phase 1 + 2 + 3）
        graph.add_node("parse", parse_node)
        graph.add_node("orchestrator", orchestrator_node)
        graph.add_node("literature_mining", literature_mining_node)
        graph.add_node("data_profiling", data_profiling_node)
        graph.add_node("geo_expert", geo_expert_node)
        graph.add_node("hypothesis_generator", hypothesis_generator_node)
        # 第 3 阶段节点
        graph.add_node("critic", critic_node)
        graph.add_node("debate", debate_node)
        graph.add_node("experiment_designer", experiment_designer_node)
        graph.add_node("scoring", scoring_node)
        graph.add_node("report_writer", report_writer_node)

        # 添加边（线性流程，Phase 3 冲奖版）
        graph.set_entry_point("parse")
        graph.add_edge("parse", "orchestrator")
        graph.add_edge("orchestrator", "literature_mining")
        graph.add_edge("literature_mining", "data_profiling")
        graph.add_edge("data_profiling", "geo_expert")
        graph.add_edge("geo_expert", "hypothesis_generator")
        # 第 3 阶段：批判 → 辩论 → 实验设计 → 评分 → 报告
        graph.add_edge("hypothesis_generator", "critic")
        graph.add_edge("critic", "debate")
        graph.add_edge("debate", "experiment_designer")
        graph.add_edge("experiment_designer", "scoring")
        graph.add_edge("scoring", "report_writer")
        graph.add_edge("report_writer", END)

        compiled = graph.compile()
        logger.info("[graph] LangGraph 状态图构建成功（Phase 3 冲奖版）")
        return compiled

    except ImportError:
        logger.warning("[graph] LangGraph 未安装，将使用手动编排回退")
        return None
    except Exception as e:
        logger.warning(f"[graph] LangGraph 构建失败: {e}，将使用手动编排回退")
        return None


# ===== 图执行 =====
async def run_graph(task_id: str) -> dict[str, Any]:
    """使用 LangGraph 执行任务。

    如果 LangGraph 不可用，回退到手动编排。

    Args:
        task_id: 任务 ID

    Returns:
        各节点输出汇总
    """
    from datetime import datetime, timezone

    from app.services.event_bus import clear_event_queue, emit_end_signal

    logger.info(f"[graph] 开始执行任务: {task_id}")

    # 推送 task_start 事件
    await emit_event(
        TaskEvent(
            event="task_start",
            task_id=task_id,
            status=TaskStatus.RUNNING.value,
            message="任务启动（LangGraph 编排）",
        )
    )

    db = SessionLocal()
    try:
        task = db.get(Task, task_id)
        if task is None:
            logger.error(f"[graph] 任务不存在: {task_id}")
            await emit_event(
                TaskEvent(
                    event="error",
                    task_id=task_id,
                    message=f"任务不存在: {task_id}",
                )
            )
            await emit_end_signal(task_id)
            return {"error": "task not found"}

        task.status = TaskStatus.RUNNING.value
        task.started_at = datetime.now(timezone.utc)
        db.add(task)
        db.commit()

        # 初始化状态
        initial_state: GraphState = {
            "task_id": task_id,
            "task": task,
            "db": db,
            "parsed_files": [],
            "upstream_results": {},
            "research_question": task.research_question,
            "direction": task.direction,
            "literature_output": {},
            "hypothesis_output": {},
            "critic_output": {},
            "debate_output": {},
            "experiment_output": {},
            "scores_output": {},
            "report_output": {},
            "error": None,
        }

        compiled = build_graph()
        if compiled is not None:
            # 使用 LangGraph 执行
            final_state = await compiled.ainvoke(initial_state)
        else:
            # 回退到手动编排
            final_state = await _manual_run(initial_state)

        # 检查任务是否已被取消（避免覆盖 CANCELLED 状态）
        if is_task_cancelled(task_id):
            logger.info(f"[graph] 检测到取消标志，任务中止: {task_id}")
            db.refresh(task)
            task.status = TaskStatus.CANCELLED.value
            task.finished_at = datetime.now(timezone.utc)
            db.add(task)
            db.commit()
            await emit_event(
                TaskEvent(
                    event="task_end",
                    task_id=task_id,
                    status=TaskStatus.CANCELLED.value,
                    message="任务已取消",
                )
            )
            return {"cancelled": True, "task_id": task_id}

        # 更新任务状态
        db.refresh(task)
        task.status = TaskStatus.SUCCESS.value
        task.finished_at = datetime.now(timezone.utc)
        task.error_message = None
        db.add(task)
        db.commit()

        await emit_event(
            TaskEvent(
                event="task_end",
                task_id=task_id,
                status=TaskStatus.SUCCESS.value,
                message="任务完成",
                payload={
                    "literature": final_state.get("literature_output", {}),
                    "hypothesis": final_state.get("hypothesis_output", {}),
                    "critic": final_state.get("critic_output", {}),
                    "debate": final_state.get("debate_output", {}),
                    "experiment": final_state.get("experiment_output", {}),
                    "scores": final_state.get("scores_output", {}),
                    "report": final_state.get("report_output", {}),
                },
            )
        )
        logger.info(f"[graph] 任务完成: {task_id}")
        return {
            "literature": final_state.get("literature_output", {}),
            "hypothesis": final_state.get("hypothesis_output", {}),
            "critic": final_state.get("critic_output", {}),
            "debate": final_state.get("debate_output", {}),
            "experiment": final_state.get("experiment_output", {}),
            "scores": final_state.get("scores_output", {}),
            "report": final_state.get("report_output", {}),
        }

    except Exception as e:
        logger.exception(f"[graph] 任务执行失败: {task_id} | {e}")
        try:
            task = db.get(Task, task_id)
            if task:
                task.status = TaskStatus.FAILED.value
                task.error_message = str(e)[:1000]
                task.finished_at = datetime.now(timezone.utc)
                db.add(task)
                db.commit()
        except Exception:
            pass

        await emit_event(
            TaskEvent(
                event="error",
                task_id=task_id,
                status=TaskStatus.FAILED.value,
                message=f"任务执行失败: {e}",
            )
        )
        await emit_event(
            TaskEvent(
                event="task_end",
                task_id=task_id,
                status=TaskStatus.FAILED.value,
                message=f"任务失败: {e}",
            )
        )
        return {"error": str(e)}

    finally:
        db.close()
        await emit_end_signal(task_id)
        import asyncio

        asyncio.get_event_loop().call_later(
            30, lambda: clear_event_queue(task_id)
        )
        # 清理取消标志
        from app.services.task_runner import clear_cancel_event

        clear_cancel_event(task_id)
        # 清理取消标志
        from app.services.task_runner import clear_cancel_event

        clear_cancel_event(task_id)


async def _manual_run(state: GraphState) -> GraphState:
    """手动编排回退（当 LangGraph 不可用时）。

    Phase 3 冲奖版流程：
    parse → orchestrator → literature_mining → data_profiling
    → geo_expert → hypothesis_generator → critic → debate
    → experiment_designer → scoring → report_writer
    """
    # 节点 0：解析文件
    parse_result = await parse_node(state)
    state["parsed_files"] = parse_result["parsed_files"]

    # 节点 1：总控 Agent
    orch_result = await orchestrator_node(state)
    state["orchestrator_output"] = orch_result["orchestrator_output"]

    # 节点 2：文献挖掘
    lit_result = await literature_mining_node(state)
    state["literature_output"] = lit_result["literature_output"]

    # 节点 3：数据分析
    data_result = await data_profiling_node(state)
    state["data_output"] = data_result["data_output"]

    # 节点 4：地质专家
    geo_result = await geo_expert_node(state)
    state["geo_output"] = geo_result["geo_output"]

    # 节点 5：假设生成
    hyp_result = await hypothesis_generator_node(state)
    state["hypothesis_output"] = hyp_result["hypothesis_output"]

    # 节点 6：批判审稿（第 3 阶段）
    critic_result = await critic_node(state)
    state["critic_output"] = critic_result["critic_output"]

    # 节点 7：辩论编排
    debate_result = await debate_node(state)
    state["debate_output"] = debate_result["debate_output"]

    # 节点 8：实验设计
    exp_result = await experiment_designer_node(state)
    state["experiment_output"] = exp_result["experiment_output"]

    # 节点 9：假设评分
    scores_result = await scoring_node(state)
    state["scores_output"] = scores_result["scores_output"]

    # 节点 10：报告生成
    rep_result = await report_writer_node(state)
    state["report_output"] = rep_result["report_output"]

    return state


# ===== 反馈迭代执行 =====
async def run_feedback(
    task_id: str,
    feedback_type: str,
    user_comment: str | None = None,
) -> dict[str, Any]:
    """执行人在回路反馈迭代（增量假设优化）。

    不重新跑完整流程，仅基于最新假设和反馈类型生成新版本。

    Args:
        task_id: 任务 ID
        feedback_type: 反馈类型
        user_comment: 用户附加评论

    Returns:
        迭代结果
    """
    from datetime import datetime, timezone

    from app.services.event_bus import clear_event_queue, emit_end_signal

    logger.info(f"[graph] 开始反馈迭代: task={task_id}, type={feedback_type}")

    await emit_event(
        TaskEvent(
            event="task_start",
            task_id=task_id,
            status=TaskStatus.RUNNING.value,
            message=f"人在回路迭代启动（反馈: {feedback_type}）",
        )
    )

    db = SessionLocal()
    try:
        task = db.get(Task, task_id)
        if task is None:
            await emit_event(
                TaskEvent(event="error", task_id=task_id, message="任务不存在")
            )
            await emit_end_signal(task_id)
            return {"error": "task not found"}

        task.status = TaskStatus.RUNNING.value
        task.started_at = datetime.now(timezone.utc)
        task.finished_at = None
        db.add(task)
        db.commit()

        # 构建上下文，注入反馈信息
        context = AgentContext(
            task=task,
            db=db,
            parsed_files=[],
            upstream_results={
                "feedback_type": feedback_type,
                "user_comment": user_comment or "",
            },
            research_question=task.research_question,
            direction=task.direction,
        )

        # 执行 HumanFeedbackAgent
        agent = HumanFeedbackAgent(context)
        result = await agent.execute()

        # 更新任务状态
        db.refresh(task)
        task.status = TaskStatus.SUCCESS.value
        task.finished_at = datetime.now(timezone.utc)
        task.error_message = None
        db.add(task)
        db.commit()

        await emit_event(
            TaskEvent(
                event="task_end",
                task_id=task_id,
                status=TaskStatus.SUCCESS.value,
                message=f"反馈迭代完成: {result.summary}",
                payload=result.output,
            )
        )
        logger.info(f"[graph] 反馈迭代完成: task={task_id}")
        return result.output

    except Exception as e:
        logger.exception(f"[graph] 反馈迭代失败: {task_id} | {e}")
        try:
            task = db.get(Task, task_id)
            if task:
                task.status = TaskStatus.FAILED.value
                task.error_message = str(e)[:1000]
                task.finished_at = datetime.now(timezone.utc)
                db.add(task)
                db.commit()
        except Exception:
            pass

        await emit_event(
            TaskEvent(
                event="error",
                task_id=task_id,
                status=TaskStatus.FAILED.value,
                message=f"反馈迭代失败: {e}",
            )
        )
        await emit_event(
            TaskEvent(
                event="task_end",
                task_id=task_id,
                status=TaskStatus.FAILED.value,
                message=f"反馈迭代失败: {e}",
            )
        )
        return {"error": str(e)}

    finally:
        db.close()
        await emit_end_signal(task_id)
        import asyncio

        asyncio.get_event_loop().call_later(
            30, lambda: clear_event_queue(task_id)
        )
        # 清理取消标志
        from app.services.task_runner import clear_cancel_event

        clear_cancel_event(task_id)
