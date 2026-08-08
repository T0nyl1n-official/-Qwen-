"""验证人在回路反馈迭代（版本递增 v1→v2）。"""

import sys
import time

import httpx

BASE = "http://localhost:8000"


def main() -> int:
    with httpx.Client(timeout=300) as c:
        # 找最近成功的任务
        r = c.get(f"{BASE}/api/tasks", params={"status": "success"})
        tasks = r.json()
        if not tasks:
            print("[ERROR] 无成功任务可测试反馈")
            return 1
        task = tasks[0]  # 最新
        task_id = task["id"]
        print(f"[task] id={task_id}")

        # 当前假设版本
        r = c.get(f"{BASE}/api/tasks/{task_id}/hypotheses")
        hyps = r.json()
        if not hyps:
            print("[ERROR] 无假设")
            return 1
        v_before = hyps[0].get("version", 1)
        print(f"[before] version={v_before}")

        # 提交反馈
        payload = {
            "feedback_type": "补充参考文献",
            "user_comment": "建议补充热液矿物包裹体证据与微裂缝定量分析文献",
        }
        r = c.post(f"{BASE}/api/tasks/{task_id}/feedback", json=payload)
        print(f"[feedback] {r.status_code} {r.json()}")

        # 轮询任务状态
        start = time.time()
        while time.time() - start < 180:
            r = c.get(f"{BASE}/api/tasks/{task_id}")
            status = r.json()["status"]
            elapsed = round(time.time() - start, 1)
            if status in ("success", "failed"):
                print(f"[done] status={status} elapsed={elapsed}s")
                break
            time.sleep(1.5)
        else:
            print(f"[TIMEOUT] 状态={status}")
            return 1

        if status != "success":
            r = c.get(f"{BASE}/api/tasks/{task_id}")
            print(f"[FAILED] {r.json().get('error_message','')[:300]}")
            return 1

        # 验证版本递增
        r = c.get(f"{BASE}/api/tasks/{task_id}/hypotheses")
        hyps = r.json()
        latest = hyps[0]
        v_after = latest.get("version", 1)
        print(f"[after] version={v_after} is_latest={latest.get('is_latest')}")
        print(f"[title] {latest.get('paper_title','')[:80]}")
        print(f"[refs] {len(latest.get('references', []))}")

        # 验证反馈历史
        r = c.get(f"{BASE}/api/tasks/{task_id}/feedbacks")
        fbs = r.json()
        print(f"[feedbacks] {len(fbs)} 条")

        if v_after > v_before:
            print(f"\n[OK] 版本递增: v{v_before} -> v{v_after}")
            return 0
        else:
            print(f"\n[FAIL] 版本未递增: v{v_before} -> v{v_after}")
            return 1


if __name__ == "__main__":
    sys.exit(main())
