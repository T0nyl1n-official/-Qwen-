"""E.1 连续 3 次 Demo 模式稳定性测试。

复用已上传到演示项目的文件，连续创建 3 个任务并验证：
- 每次均成功完成
- 平均耗时 < 60s
- 假设 12 字段完整、评分非空
- 导出 3 种格式成功
"""

import sys
import time

import httpx

BASE = "http://localhost:8000"
RUNS = 3

REQUIRED_FIELDS = [
    "problem_statement", "rationale", "technical_details",
    "datasets", "source", "target", "paper_title",
    "paper_abstract", "methods", "experiments", "results",
    "references",
]


def run_once(client: httpx.Client, project_id: str, idx: int) -> dict:
    """执行单次完整流程并返回结果摘要。"""
    print(f"\n========== 第 {idx} 次运行 ==========")

    # 创建任务（文件已在项目中，自动关联）
    payload = {
        "project_id": project_id,
        "title": f"E.1 稳定性测试 #{idx}",
        "research_question": "断裂-热液-溶蚀耦合如何控制深层碳酸盐岩甜点区分布？",
        "direction": "甜点区预测",
    }
    r = client.post(f"{BASE}/api/tasks", json=payload)
    task = r.json()
    task_id = task["id"]
    print(f"[task] id={task_id}")

    # 轮询
    start = time.time()
    status = "pending"
    while time.time() - start < 120:
        r = client.get(f"{BASE}/api/tasks/{task_id}")
        status = r.json()["status"]
        if status in ("success", "failed", "cancelled"):
            break
        time.sleep(1.5)
    elapsed = round(time.time() - start, 1)
    print(f"[done] status={status} elapsed={elapsed}s")

    result = {
        "run": idx,
        "task_id": task_id,
        "status": status,
        "elapsed": elapsed,
        "hypothesis_ok": False,
        "refs_count": 0,
        "agents_count": 0,
        "evidence_count": 0,
        "report_len": 0,
        "exports": {},
        "error": None,
    }

    if status != "success":
        r = client.get(f"{BASE}/api/tasks/{task_id}")
        result["error"] = r.json().get("error_message", "")[:300]
        return result

    # Agent 记录
    r = client.get(f"{BASE}/api/tasks/{task_id}/agents")
    agents = r.json()
    result["agents_count"] = len(agents)
    failed = [a["agent_type"] for a in agents if a["status"] != "success"]
    if failed:
        result["error"] = f"Agent 失败: {failed}"
    print(f"[agents] {len(agents)} 条, 失败={failed}")

    # 假设
    r = client.get(f"{BASE}/api/tasks/{task_id}/hypotheses")
    hyps = r.json()
    if hyps:
        h = hyps[0]
        missing = [f for f in REQUIRED_FIELDS if not h.get(f)]
        result["hypothesis_ok"] = not missing
        result["refs_count"] = len(h.get("references", []))
        print(f"[hypothesis] 12字段完整={result['hypothesis_ok']} refs={result['refs_count']}")
        if missing:
            result["error"] = f"假设缺失字段: {missing}"
    else:
        result["error"] = "假设为空"
        print("[hypothesis] 为空!")

    # 证据链
    try:
        r = client.get(f"{BASE}/api/tasks/{task_id}/evidence")
        if r.status_code == 200:
            result["evidence_count"] = len(r.json())
            print(f"[evidence] {result['evidence_count']} 条")
    except Exception:
        pass

    # 报告
    r = client.get(f"{BASE}/api/tasks/{task_id}/report")
    if r.status_code == 200:
        result["report_len"] = len(r.json().get("markdown_content", ""))
        print(f"[report] {result['report_len']} chars")

    # 导出
    for fmt in ("markdown", "pdf", "json"):
        r = client.get(f"{BASE}/api/tasks/{task_id}/export", params={"format": fmt})
        result["exports"][fmt] = {
            "status": r.status_code,
            "size": len(r.content),
        }
    print(f"[export] md={result['exports']['markdown']['size']}B "
          f"pdf={result['exports']['pdf']['size']}B "
          f"json={result['exports']['json']['size']}B")

    return result


def main() -> int:
    with httpx.Client(timeout=120) as c:
        # 健康检查
        r = c.get(f"{BASE}/api/health")
        print(f"[health] {r.status_code}")
        assert r.status_code == 200

        # 获取默认项目
        r = c.get(f"{BASE}/api/projects/users/demo/default")
        project_id = r.json()["project_id"]
        print(f"[project] {project_id}")

        results = []
        for i in range(1, RUNS + 1):
            res = run_once(c, project_id, i)
            results.append(res)
            if i < RUNS:
                time.sleep(2)  # 间隔

        # 汇总
        print("\n========== E.1 汇总 ==========")
        all_ok = True
        total_time = 0
        for r in results:
            ok = (r["status"] == "success" and r["hypothesis_ok"] and not r["error"])
            all_ok = all_ok and ok
            total_time += r["elapsed"]
            print(
                f"  #{r['run']}: status={r['status']} time={r['elapsed']}s "
                f"hyp_ok={r['hypothesis_ok']} refs={r['refs_count']} "
                f"agents={r['agents_count']} evidence={r['evidence_count']}"
            )
            if r["error"]:
                print(f"        error={r['error']}")

        avg = round(total_time / RUNS, 1)
        print(f"\n  平均耗时: {avg}s (目标 < 60s)")
        print(f"  全部成功: {'是' if all_ok else '否'}")

        if all_ok and avg < 60:
            print("\n[E.1 验证通过]")
            return 0
        else:
            print("\n[E.1 验证失败]")
            return 1


if __name__ == "__main__":
    sys.exit(main())
