"""D.2 带文件上传的完整流程测试脚本。

步骤：
1. 获取默认演示项目
2. 上传 CSV / TXT / SVG 三类文件
3. 创建任务并关联文件
4. 轮询任务状态直到完成
5. 验证证据链 / 假设 / 报告
"""

import sys
import time
from pathlib import Path

import httpx

BASE = "http://localhost:8000"
EXAMPLES = Path(__file__).resolve().parent.parent / "examples"

# 待上传文件（文件名, 期望类型）
FILES = [
    ("sample_well_log.csv", "csv"),
    ("sample_basin_context.txt", "text"),
    ("sample_seismic.svg", "image"),
]


def main() -> int:
    with httpx.Client(timeout=120) as c:
        # 1. 健康检查
        r = c.get(f"{BASE}/api/health")
        print(f"[health] {r.status_code} {r.json()}")
        assert r.status_code == 200

        # 2. 获取默认项目
        r = c.get(f"{BASE}/api/projects/users/demo/default")
        proj = r.json()
        project_id = proj["project_id"]
        print(f"[default_project] {proj}")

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
            print(f"[upload OK] {name} -> file_id={data['file_id']} type={data['file_type']}")
            file_ids.append(data["file_id"])

        # 4. 创建任务
        payload = {
            "project_id": project_id,
            "title": "D.2 带文件上传完整流程测试",
            "research_question": "断裂-热液-溶蚀耦合如何控制深层碳酸盐岩甜点区分布？",
            "direction": "甜点区预测",
            "file_ids": file_ids,
        }
        r = c.post(f"{BASE}/api/tasks", json=payload)
        task = r.json()
        task_id = task["id"]
        print(f"[task created] id={task_id} status={task['status']}")

        # 5. 轮询状态
        start = time.time()
        final_status = None
        while time.time() - start < 120:
            r = c.get(f"{BASE}/api/tasks/{task_id}")
            t = r.json()
            final_status = t["status"]
            elapsed = int(time.time() - start)
            if final_status in ("success", "failed", "cancelled"):
                print(f"[task done] status={final_status} elapsed={elapsed}s")
                break
            print(f"[poll] status={final_status} elapsed={elapsed}s")
            time.sleep(2)
        else:
            print(f"[TIMEOUT] 120s 内未完成，最终状态={final_status}")
            return 1

        if final_status != "success":
            r = c.get(f"{BASE}/api/tasks/{task_id}")
            err = r.json().get("error_message", "")
            print(f"[FAILED] error={err[:500]}")
            return 1

        # 6. 验证 Agent 执行记录
        r = c.get(f"{BASE}/api/tasks/{task_id}/agents")
        agents = r.json()
        print(f"[agents] 共 {len(agents)} 条执行记录")
        for a in agents:
            print(
                f"  - {a['agent_type']}: {a['status']} "
                f"tokens={a.get('token_usage')}"
            )

        # 7. 验证假设
        r = c.get(f"{BASE}/api/tasks/{task_id}/hypotheses")
        hyps = r.json()
        if not hyps:
            print("[WARN] 假设列表为空")
        else:
            h = hyps[0]
            required = [
                "problem_statement", "rationale", "technical_details",
                "datasets", "source", "target", "paper_title",
                "paper_abstract", "methods", "experiments", "results",
                "references",
            ]
            missing = [f for f in required if not h.get(f)]
            refs = h.get("references", [])
            print(
                f"[hypothesis] id={h['id']} version={h.get('version')} "
                f"refs_count={len(refs)}"
            )
            print(f"  title={h.get('paper_title', '')[:80]}")
            if missing:
                print(f"  [WARN] 缺失字段: {missing}")
            else:
                print("  [OK] 12 字段完整")
            for i, ref in enumerate(refs[:5]):
                print(f"  ref[{i}]: {ref.get('title','')[:60]}")

        # 8. 验证证据链
        try:
            r = c.get(f"{BASE}/api/tasks/{task_id}/evidence")
            if r.status_code == 200:
                evs = r.json()
                print(f"[evidence] 共 {len(evs)} 条证据")
                for e in evs[:8]:
                    print(
                        f"  - type={e.get('evidence_type')} "
                        f"src={e.get('source_title','')[:50]}"
                    )
            else:
                print(f"[evidence] {r.status_code} {r.text[:200]}")
        except Exception as e:
            print(f"[evidence ERR] {e}")

        # 9. 验证报告
        r = c.get(f"{BASE}/api/tasks/{task_id}/report")
        if r.status_code == 200:
            rep = r.json()
            md = rep.get("markdown_content", "")
            print(f"[report] markdown 长度={len(md)} chars")
        else:
            print(f"[report] {r.status_code} {r.text[:200]}")

        # 10. 验证导出
        for fmt in ("markdown", "pdf", "json"):
            r = c.get(
                f"{BASE}/api/tasks/{task_id}/export",
                params={"format": fmt},
            )
            size = len(r.content)
            print(f"[export {fmt}] status={r.status_code} size={size}B")

        print("\n[D.2 验证完成]")
        return 0


if __name__ == "__main__":
    sys.exit(main())
