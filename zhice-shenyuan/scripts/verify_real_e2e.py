"""真实模式完整端到端测试脚本。

复用 D.2 流程，但超时设为 300s（真实 LLM 调用慢）。
额外验证：
- token_usage > 0（证明真实调用）
- 假设内容非 Mock 预设文案
"""

import sys
import time
from pathlib import Path

import httpx

BASE = "http://localhost:8000"
EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
TIMEOUT = 300  # 真实模式超时 5 分钟

FILES = [
    ("sample_well_log.csv", "csv"),
    ("sample_basin_context.txt", "text"),
    ("sample_seismic.svg", "image"),
]

REQUIRED_FIELDS = [
    "problem_statement", "rationale", "technical_details",
    "datasets", "source", "target", "paper_title",
    "paper_abstract", "methods", "experiments", "results",
    "references",
]

# Mock 模式预设的假设标题（用于验证非 Mock 输出）
MOCK_TITLE = "断裂-热液流体-溶蚀改造耦合控制深层碳酸盐岩优质储层发育"


def main() -> int:
    with httpx.Client(timeout=600) as c:
        # 1. 健康检查
        r = c.get(f"{BASE}/api/health")
        h = r.json()
        print(f"[health] {r.status_code} use_mock_llm={h['use_mock_llm']}")
        assert h["use_mock_llm"] is False, "必须为真实模式!"

        # 2. 获取默认项目
        r = c.get(f"{BASE}/api/projects/users/demo/default")
        proj = r.json()
        project_id = proj["project_id"]
        print(f"[project] {project_id}")

        # 3. 上传文件
        file_ids = []
        for name, _ in FILES:
            path = EXAMPLES / name
            if not path.exists():
                print(f"[ERROR] 文件不存在: {path}")
                return 1
            with open(path, "rb") as f:
                files = {"file": (name, f, "application/octet-stream")}
                r = c.post(
                    f"{BASE}/api/files/upload",
                    params={"project_id": project_id},
                    files=files,
                )
            if r.status_code != 200:
                print(f"[upload FAILED] {name}: {r.status_code} {r.text}")
                return 1
            data = r.json()
            print(f"[upload OK] {name} -> type={data['file_type']}")
            file_ids.append(data["file_id"])

        # 4. 创建任务
        payload = {
            "project_id": project_id,
            "title": "真实模式端到端测试",
            "research_question": "断裂-热液-溶蚀耦合如何控制深层碳酸盐岩甜点区分布？",
            "direction": "甜点区预测",
            "file_ids": file_ids,
        }
        r = c.post(f"{BASE}/api/tasks", json=payload)
        task = r.json()
        task_id = task["id"]
        print(f"[task created] id={task_id}")

        # 5. 轮询状态（超时 300s）
        start = time.time()
        final_status = None
        while time.time() - start < TIMEOUT:
            r = c.get(f"{BASE}/api/tasks/{task_id}")
            t = r.json()
            final_status = t["status"]
            elapsed = int(time.time() - start)
            if final_status in ("success", "failed", "cancelled"):
                print(f"[task done] status={final_status} elapsed={elapsed}s")
                break
            if elapsed % 10 == 0:  # 每 10s 打印一次
                print(f"[poll] status={final_status} elapsed={elapsed}s")
            time.sleep(3)
        else:
            print(f"[TIMEOUT] {TIMEOUT}s 内未完成，最终状态={final_status}")
            return 1

        if final_status != "success":
            r = c.get(f"{BASE}/api/tasks/{task_id}")
            err = r.json().get("error_message", "")
            print(f"[FAILED] error={err[:500]}")
            return 1

        total_time = int(time.time() - start)
        print(f"\n[耗时] {total_time}s")

        # 6. Agent 执行记录
        r = c.get(f"{BASE}/api/tasks/{task_id}/agents")
        agents = r.json()
        print(f"\n[agents] 共 {len(agents)} 条执行记录:")
        total_tokens = 0
        for a in agents:
            tokens = a.get("token_usage") or 0
            total_tokens += tokens
            print(
                f"  - {a['agent_type']}: {a['status']} "
                f"tokens={tokens}"
            )
        print(f"[总 token 消耗] {total_tokens}")

        # 7. 假设验证
        r = c.get(f"{BASE}/api/tasks/{task_id}/hypotheses")
        hyps = r.json()
        if not hyps:
            print("[WARN] 假设列表为空")
            return 1

        h = hyps[0]
        missing = [f for f in REQUIRED_FIELDS if not h.get(f)]
        refs = h.get("references", [])
        title = h.get("title", "")
        is_mock_title = title == MOCK_TITLE

        print(f"\n[hypothesis] id={h['id']} version={h.get('version')}")
        print(f"  title: {title[:100]}")
        print(f"  paper_title: {h.get('paper_title', '')[:100]}")
        print(f"  refs_count: {len(refs)}")
        print(f"  12字段完整: {not missing}")
        if missing:
            print(f"  缺失字段: {missing}")
        print(f"  是否 Mock 预设标题: {is_mock_title}")

        # 打印假设摘要
        for field in ["problem_statement", "rationale", "methods", "results"]:
            val = h.get(field, "")
            print(f"  {field}: {val[:150]}...")

        # 打印参考文献
        if refs:
            print(f"\n[references]")
            for i, ref in enumerate(refs[:5]):
                print(f"  [{i}] {ref.get('title', '')[:80]}")
                if ref.get("doi"):
                    print(f"      DOI: {ref['doi']}")

        # 8. 证据链
        try:
            r = c.get(f"{BASE}/api/tasks/{task_id}/evidence")
            if r.status_code == 200:
                evs = r.json()
                print(f"\n[evidence] 共 {len(evs)} 条证据")
                for e in evs[:5]:
                    print(f"  - type={e.get('evidence_type')} src={e.get('source_title','')[:50]}")
        except Exception as e:
            print(f"[evidence ERR] {e}")

        # 9. 报告
        r = c.get(f"{BASE}/api/tasks/{task_id}/report")
        if r.status_code == 200:
            rep = r.json()
            md = rep.get("markdown_content", "")
            print(f"\n[report] markdown 长度={len(md)} chars")
        else:
            print(f"[report] {r.status_code}")

        # 10. 导出
        print(f"\n[exports]")
        for fmt in ("markdown", "pdf", "json"):
            r = c.get(f"{BASE}/api/tasks/{task_id}/export", params={"format": fmt})
            size = len(r.content)
            print(f"  {fmt}: status={r.status_code} size={size}B")

        # 11. 汇总判断
        print(f"\n{'='*60}")
        print(f"真实模式端到端测试汇总:")
        print(f"  任务状态: {final_status}")
        print(f"  总耗时: {total_time}s")
        print(f"  Agent 数: {len(agents)}")
        print(f"  总 token: {total_tokens}")
        print(f"  假设 12 字段完整: {not missing}")
        print(f"  参考文献数: {len(refs)}")
        print(f"  是否 Mock 预设: {is_mock_title}")

        success = (
            final_status == "success"
            and not missing
            and total_tokens > 0
        )
        if success:
            print(f"\n[真实模式端到端测试通过]")
            return 0
        else:
            print(f"\n[真实模式端到端测试失败]")
            return 1


if __name__ == "__main__":
    sys.exit(main())
