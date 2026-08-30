"""端到端真实测试脚本（启用真实 Qwen API）。

串联全部 /api 端点，自动上传样例文件、创建任务、监听 SSE、收集结果，
验证 Qwen_main 集成落地后的完整流程：
1. 真实 Qwen API 被调用（/api/qwen/calls 含 mode=real 记录）
2. RAG 优雅降级（无 FAISS 索引时文献挖掘 Agent 正常运行）
3. CV 优雅降级（图像解析时 fault_segmentation.available=false）
4. LangGraph 完整 Agent 编排流程跑通
5. 任务终态 SUCCESS，报告非空

运行前提：
- 后端已启动（uvicorn app.main:app --port 8000 或 start.bat）
- .env 已配置真实 DASHSCOPE_API_KEY 且 USE_MOCK_LLM=false
- venv 依赖已安装（httpx + httpx-sse）

运行方式（在 backend/ 目录下）：
    .venv\\Scripts\\python.exe -m scripts.run_real_test

输出：
- 控制台实时打印每步 [OK]/[FAIL]
- experiments/real_test_report_{timestamp}.json 详细报告
"""
from __future__ import annotations

import asyncio
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx

# 尝试导入 httpx-sse（用于 SSE 监听）
try:
    from httpx_sse import aconnect_sse
    _HAS_SSE = True
except ImportError:
    _HAS_SSE = False


# ===== 配置常量 =====
BACKEND_URL = "http://127.0.0.1:8000"
DEMO_USER_ID = "demo"
# 脚本位于 backend/scripts/，样例在 techSolution/examples/
BACKEND_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_DIR = BACKEND_ROOT.parent / "examples"
EXPERIMENTS_DIR = BACKEND_ROOT / "experiments"

# 任务超时（LangGraph 完整 10 节点流程 + 真实 Qwen 调用，预留 10 分钟）
TASK_TIMEOUT = 600
# HTTP 请求超时
HTTP_TIMEOUT = 30
# 任务轮询间隔
POLL_INTERVAL = 3

# 测试任务参数
RESEARCH_QUESTION = "某盆地深层碳酸盐岩储层甜点区的主控因素与预测方法"
DIRECTION = "甜点区预测"
TASK_TITLE = "真实测试-碳酸盐岩甜点区预测"


# ===== 测试报告 =====
class TestReport:
    """收集每步结果，终末生成 JSON 报告。"""

    def __init__(self) -> None:
        self.steps: list[dict[str, Any]] = []
        self.task_id: str | None = None
        self.project_id: str | None = None
        self.file_ids: dict[str, str] = {}  # filename -> file_id
        self.agent_chain: list[str] = []
        self.qwen_call_count = 0
        self.start_time = time.time()

    def add(self, step: int, name: str, ok: bool, detail: str = "",
            data: dict[str, Any] | None = None) -> None:
        """记录一步测试结果。"""
        elapsed = round(time.time() - self.start_time, 1)
        marker = "OK  " if ok else "FAIL"
        print(f"  [{marker}] 步骤{step:>2} {name} ({elapsed}s)")
        if detail:
            print(f"         {detail}")
        self.steps.append({
            "step": step,
            "name": name,
            "ok": ok,
            "detail": detail,
            "elapsed": elapsed,
            "data": data or {},
        })

    def summary(self) -> dict[str, Any]:
        """生成汇总。"""
        passed = sum(1 for s in self.steps if s["ok"])
        total = len(self.steps)
        return {
            "total": total,
            "passed": passed,
            "failed": total - passed,
            "duration_sec": round(time.time() - self.start_time, 1),
            "task_id": self.task_id,
            "project_id": self.project_id,
            "file_ids": self.file_ids,
            "agent_chain": self.agent_chain,
            "qwen_call_count": self.qwen_call_count,
            "all_passed": passed == total,
            "steps": self.steps,
        }

    def save(self) -> Path:
        """保存 JSON 报告到 experiments/ 目录。"""
        EXPERIMENTS_DIR.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = EXPERIMENTS_DIR / f"real_test_report_{ts}.json"
        path.write_text(
            json.dumps(self.summary(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return path


# ===== 工具函数 =====
def _truncate(s: str, n: int = 200) -> str:
    """截断字符串用于打印。"""
    s = str(s)
    return s if len(s) <= n else s[:n] + "..."


# ===== 测试步骤 =====
async def step_1_health(client: httpx.AsyncClient, report: TestReport) -> bool:
    """步骤1：健康检查，确认真实模式。"""
    try:
        r = await client.get("/api/health", timeout=HTTP_TIMEOUT)
        r.raise_for_status()
        data = r.json()
        ok = data.get("status") == "ok" and data.get("use_mock_llm") is False
        report.add(1, "健康检查", ok,
                   f"status={data.get('status')} use_mock_llm={data.get('use_mock_llm')}",
                   data)
        return ok
    except Exception as e:
        report.add(1, "健康检查", False, str(e))
        return False


async def step_2_default_project(client: httpx.AsyncClient, report: TestReport) -> bool:
    """步骤2：获取默认演示项目。"""
    try:
        r = await client.get(f"/api/projects/users/{DEMO_USER_ID}/default",
                             timeout=HTTP_TIMEOUT)
        r.raise_for_status()
        data = r.json()
        project_id = data.get("project_id")
        ok = bool(project_id)
        report.project_id = project_id
        report.add(2, "获取默认项目", ok,
                   f"project_id={project_id} name={_truncate(data.get('name',''), 60)}",
                   data)
        return ok
    except Exception as e:
        report.add(2, "获取默认项目", False, str(e))
        return False


async def step_3_upload_text(client: httpx.AsyncClient, report: TestReport) -> bool:
    """步骤3：上传盆地背景文本文件。"""
    try:
        file_path = SAMPLE_DIR / "sample_basin_context.txt"
        if not file_path.exists():
            report.add(3, "上传文本文件", False, f"文件不存在: {file_path}")
            return False
        with open(file_path, "rb") as f:
            files = {"file": (file_path.name, f, "text/plain")}
            r = await client.post(
                "/api/files/upload",
                params={"project_id": report.project_id},
                files=files,
                timeout=HTTP_TIMEOUT,
            )
        r.raise_for_status()
        data = r.json()
        file_id = data.get("file_id")
        report.file_ids[file_path.name] = file_id
        ok = bool(file_id) and data.get("file_type") == "text"
        report.add(3, "上传文本文件", ok,
                   f"file_id={file_id} type={data.get('file_type')}", data)
        return ok
    except Exception as e:
        report.add(3, "上传文本文件", False, str(e))
        return False


async def step_4_upload_image(client: httpx.AsyncClient, report: TestReport) -> bool:
    """步骤4：上传地震剖面 SVG 图像（触发 fault_segmenter 降级路径）。"""
    try:
        file_path = SAMPLE_DIR / "sample_seismic.svg"
        if not file_path.exists():
            report.add(4, "上传图像文件", False, f"文件不存在: {file_path}")
            return False
        with open(file_path, "rb") as f:
            files = {"file": (file_path.name, f, "image/svg+xml")}
            r = await client.post(
                "/api/files/upload",
                params={"project_id": report.project_id},
                files=files,
                timeout=HTTP_TIMEOUT,
            )
        r.raise_for_status()
        data = r.json()
        file_id = data.get("file_id")
        report.file_ids[file_path.name] = file_id
        ok = bool(file_id) and data.get("file_type") == "image"
        report.add(4, "上传图像文件", ok,
                   f"file_id={file_id} type={data.get('file_type')}", data)
        return ok
    except Exception as e:
        report.add(4, "上传图像文件", False, str(e))
        return False


async def step_5_list_files(client: httpx.AsyncClient, report: TestReport) -> bool:
    """步骤5：验证文件列表。"""
    try:
        r = await client.get("/api/files",
                             params={"project_id": report.project_id},
                             timeout=HTTP_TIMEOUT)
        r.raise_for_status()
        data = r.json()
        ok = len(data) >= 2
        report.add(5, "列出文件", ok,
                   f"文件数={len(data)}", {"count": len(data)})
        return ok
    except Exception as e:
        report.add(5, "列出文件", False, str(e))
        return False


async def step_6_create_task(client: httpx.AsyncClient, report: TestReport) -> bool:
    """步骤6：创建并启动 AI 分析任务。"""
    try:
        payload = {
            "project_id": report.project_id,
            "title": TASK_TITLE,
            "research_question": RESEARCH_QUESTION,
            "direction": DIRECTION,
        }
        r = await client.post("/api/tasks", json=payload, timeout=HTTP_TIMEOUT)
        r.raise_for_status()
        data = r.json()
        task_id = data.get("id")
        report.task_id = task_id
        ok = bool(task_id) and data.get("status") == "pending"
        report.add(6, "创建任务", ok,
                   f"task_id={task_id} status={data.get('status')}", data)
        return ok
    except Exception as e:
        report.add(6, "创建任务", False, str(e))
        return False


async def step_7_8_sse_and_poll(
    client: httpx.AsyncClient, report: TestReport
) -> bool:
    """步骤7+8：监听 SSE 事件 + 轮询任务状态，直到 task_end 或超时。

    SSE 优先（更实时），断开/不可用时回退到轮询。
    """
    if report.task_id is None:
        report.add(7, "SSE 监听 + 轮询", False, "task_id 为空")
        return False

    print(f"  [....] 步骤 7+8 监听任务事件 + 轮询状态（超时 {TASK_TIMEOUT}s）...")

    sse_ok = False
    final_status = None

    # 并发：SSE 监听 + 轮询
    async def listen_sse() -> None:
        nonlocal sse_ok, final_status
        if not _HAS_SSE:
            print("         [WARN] httpx-sse 未安装，跳过 SSE，仅轮询")
            return
        try:
            async with aconnect_sse(
                client, "GET", f"/api/tasks/{report.task_id}/events",
                timeout=httpx.Timeout(TASK_TIMEOUT, read=TASK_TIMEOUT),
            ) as event_source:
                async for sse_event in event_source.aiter_sse():
                    if sse_event.event == "ping":
                        continue
                    try:
                        payload = json.loads(sse_event.data)
                    except (json.JSONDecodeError, TypeError):
                        payload = {"raw": sse_event.data}
                    ev_type = payload.get("event") or sse_event.event
                    agent = payload.get("agent_type")
                    msg = payload.get("message", "")
                    status = payload.get("status", "")
                    if agent and agent not in report.agent_chain:
                        report.agent_chain.append(agent)
                    print(f"         [SSE] {ev_type} agent={agent} status={status} {_truncate(msg, 80)}")
                    if ev_type == "task_end":
                        # SSE 收到 task_end，记录终态
                        final_status = payload.get("status") or status
                        return
        except Exception as e:
            print(f"         [WARN] SSE 断开: {e}（回退轮询）")

    async def poll_status() -> None:
        nonlocal final_status
        deadline = time.time() + TASK_TIMEOUT
        while time.time() < deadline:
            try:
                r = await client.get(f"/api/tasks/{report.task_id}",
                                     timeout=HTTP_TIMEOUT)
                if r.status_code == 200:
                    data = r.json()
                    final_status = data.get("status")
                    if final_status in ("success", "failed", "cancelled"):
                        return
            except Exception:
                pass
            await asyncio.sleep(POLL_INTERVAL)
        # 超时取消任务
        try:
            await client.post(f"/api/tasks/{report.task_id}/cancel",
                              timeout=HTTP_TIMEOUT)
            print("         [WARN] 任务超时，已取消")
        except Exception:
            pass

    # 并发运行 SSE 和轮询，先结束的让另一个退出
    sse_task = asyncio.create_task(listen_sse())
    poll_task = asyncio.create_task(poll_status())
    done, pending = await asyncio.wait(
        {sse_task, poll_task}, return_when=asyncio.FIRST_COMPLETED,
        timeout=TASK_TIMEOUT + 10,
    )
    for p in pending:
        p.cancel()

    # 兜底：若 SSE 未捕获终态，再查一次任务状态
    if final_status not in ("success", "failed", "cancelled"):
        try:
            r = await client.get(f"/api/tasks/{report.task_id}", timeout=HTTP_TIMEOUT)
            if r.status_code == 200:
                final_status = r.json().get("status")
        except Exception:
            pass

    ok = final_status == "success"
    report.add(7, "SSE 监听 + 轮询", ok,
               f"终态={final_status} Agent链={report.agent_chain}",
               {"final_status": final_status, "agent_chain": report.agent_chain})
    return ok


async def step_9_agent_runs(client: httpx.AsyncClient, report: TestReport) -> bool:
    """步骤9：查询 Agent 执行记录。"""
    try:
        r = await client.get(f"/api/tasks/{report.task_id}/agents",
                             timeout=HTTP_TIMEOUT)
        r.raise_for_status()
        data = r.json()
        agent_types = [d.get("agent_type") for d in data]
        ok = len(data) > 0
        report.add(9, "Agent 执行记录", ok,
                   f"数量={len(data)} 类型={agent_types}",
                   {"count": len(data), "agent_types": agent_types})
        return ok
    except Exception as e:
        report.add(9, "Agent 执行记录", False, str(e))
        return False


async def step_10_hypotheses(client: httpx.AsyncClient, report: TestReport) -> bool:
    """步骤10：查询假设生成结果。"""
    try:
        r = await client.get(f"/api/tasks/{report.task_id}/hypotheses",
                             timeout=HTTP_TIMEOUT)
        r.raise_for_status()
        data = r.json()
        ok = len(data) > 0
        # 假设字段数（第一个假设的 keys）
        field_count = len(data[0]) if data else 0
        report.add(10, "假设生成", ok,
                   f"假设数={len(data)} 字段数={field_count}",
                   {"count": len(data), "field_count": field_count})
        return ok
    except Exception as e:
        report.add(10, "假设生成", False, str(e))
        return False


async def step_11_evidence(client: httpx.AsyncClient, report: TestReport) -> bool:
    """步骤11：查询证据列表，验证 RAG 降级时不报错。"""
    try:
        r = await client.get(f"/api/tasks/{report.task_id}/evidence",
                             timeout=HTTP_TIMEOUT)
        r.raise_for_status()
        data = r.json()
        # 统计证据类型
        ev_types = {}
        for ev in data:
            t = ev.get("evidence_type", "未知")
            ev_types[t] = ev_types.get(t, 0) + 1
        rag_evidence = ev_types.get("知识库检索", 0)
        ok = len(data) > 0
        report.add(11, "证据列表（RAG 降级验证）", ok,
                   f"证据数={len(data)} 类型分布={ev_types} 知识库检索={rag_evidence}（应=0）",
                   {"count": len(data), "types": ev_types, "rag_count": rag_evidence})
        return ok
    except Exception as e:
        report.add(11, "证据列表", False, str(e))
        return False


async def step_12_report(client: httpx.AsyncClient, report: TestReport) -> bool:
    """步骤12：查询最终报告。"""
    try:
        r = await client.get(f"/api/tasks/{report.task_id}/report",
                             timeout=HTTP_TIMEOUT)
        r.raise_for_status()
        data = r.json()
        # 报告内容（字段名 markdown_content，见 schemas/report.py ReportOut）
        content = data.get("markdown_content", "") or ""
        ok = len(content) > 100
        report.add(12, "最终报告", ok,
                   f"报告字数={len(content)} 版本={data.get('version')} "
                   f"full_json键={list(data.get('full_json', {}).keys())[:5]}",
                   {"content_length": len(content)})
        return ok
    except Exception as e:
        report.add(12, "最终报告", False, str(e))
        return False


async def step_13_export(client: httpx.AsyncClient, report: TestReport) -> bool:
    """步骤13：导出报告（Markdown 格式）。"""
    try:
        r = await client.get(
            f"/api/tasks/{report.task_id}/export",
            params={"format": "markdown"},
            timeout=HTTP_TIMEOUT,
        )
        r.raise_for_status()
        content_length = len(r.content)
        content_type = r.headers.get("content-type", "")
        ok = content_length > 100
        report.add(13, "导出报告", ok,
                   f"字节数={content_length} content-type={content_type}",
                   {"bytes": content_length})
        return ok
    except Exception as e:
        report.add(13, "导出报告", False, str(e))
        return False


async def step_14_qwen_calls(client: httpx.AsyncClient, report: TestReport) -> bool:
    """步骤14：查询 Qwen 调用记录（比赛凭证），验证 mode=real。"""
    try:
        r = await client.get("/api/qwen/calls", timeout=HTTP_TIMEOUT)
        r.raise_for_status()
        data = r.json()
        report.qwen_call_count = len(data)
        # 检查是否有 mode=real 的调用
        real_modes = [d for d in data if d.get("mode") == "real"]
        ok = len(real_modes) > 0
        report.add(14, "Qwen 调用记录（真实模式凭证）", ok,
                   f"总调用={len(data)} real调用={len(real_modes)} "
                   f"mock调用={len(data)-len(real_modes)}",
                   {"total": len(data), "real": len(real_modes)})
        return ok
    except Exception as e:
        report.add(14, "Qwen 调用记录", False, str(e))
        return False


async def step_15_image_parsed(client: httpx.AsyncClient, report: TestReport) -> bool:
    """步骤15：查询图像解析结果，验证 CV 降级（fault_segmentation.available=false）。"""
    svg_filename = "sample_seismic.svg"
    file_id = report.file_ids.get(svg_filename)
    if not file_id:
        report.add(15, "图像解析（CV 降级验证）", False,
                   f"未找到 {svg_filename} 的 file_id")
        return False
    try:
        r = await client.get(f"/api/files/{file_id}/parsed",
                             timeout=HTTP_TIMEOUT)
        r.raise_for_status()
        data = r.json()
        fault_seg = data.get("fault_segmentation")
        # CV 降级：available 应为 False 或 None
        available = fault_seg.get("available") if fault_seg else None
        ok = available is False or available is None
        report.add(15, "图像解析（CV 降级验证）", ok,
                   f"fault_segmentation.available={available} "
                   f"message={fault_seg.get('message','') if fault_seg else 'None'}",
                   {"available": available})
        return ok
    except Exception as e:
        report.add(15, "图像解析", False, str(e))
        return False


# ===== 主流程 =====
async def main() -> int:
    print("=" * 70)
    print("智策深源 - 端到端真实测试（启用真实 Qwen API）")
    print("=" * 70)
    print(f"后端地址: {BACKEND_URL}")
    print(f"样例目录: {SAMPLE_DIR}")
    print(f"任务超时: {TASK_TIMEOUT}s")
    print()

    report = TestReport()

    async with httpx.AsyncClient(base_url=BACKEND_URL) as client:
        # 步骤 1-6：准备阶段
        print("[准备阶段]")
        await step_1_health(client, report)
        await step_2_default_project(client, report)
        if report.project_id:
            await step_3_upload_text(client, report)
            await step_4_upload_image(client, report)
            await step_5_list_files(client, report)
            await step_6_create_task(client, report)

        # 步骤 7+8：任务执行阶段（SSE + 轮询）
        if report.task_id:
            print("\n[执行阶段]")
            await step_7_8_sse_and_poll(client, report)

        # 步骤 9-15：结果验证阶段
        print("\n[结果验证阶段]")
        if report.task_id:
            await step_9_agent_runs(client, report)
            await step_10_hypotheses(client, report)
            await step_11_evidence(client, report)
            await step_12_report(client, report)
            await step_13_export(client, report)
        await step_14_qwen_calls(client, report)
        if "sample_seismic.svg" in report.file_ids:
            await step_15_image_parsed(client, report)

    # 汇总
    print("\n" + "=" * 70)
    summary = report.summary()
    print(f"测试完成：{summary['passed']}/{summary['total']} 通过，"
          f"{summary['failed']} 失败，耗时 {summary['duration_sec']}s")
    print(f"  task_id:        {summary['task_id']}")
    print(f"  project_id:     {summary['project_id']}")
    print(f"  Agent 链路:     {summary['agent_chain']}")
    print(f"  Qwen 调用数:    {summary['qwen_call_count']}")
    print(f"  全部通过:       {summary['all_passed']}")
    print("=" * 70)

    # 保存报告
    report_path = report.save()
    print(f"\n详细报告已保存: {report_path}")

    return 0 if summary["all_passed"] else 1


if __name__ == "__main__":
    import sys
    sys.exit(asyncio.run(main()))
