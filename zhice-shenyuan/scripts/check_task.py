"""检查任务状态和 Agent 执行进度。"""
import sys
import httpx

BASE = "http://localhost:8000"


def main():
    task_id = sys.argv[1] if len(sys.argv) > 1 else "40894198e4204442af9299da291ab1a2"
    with httpx.Client(timeout=30) as c:
        r = c.get(f"{BASE}/api/tasks/{task_id}")
        t = r.json()
        print(f"任务: {t.get('title')}")
        print(f"状态: {t['status']}")
        print(f"错误: {t.get('error_message', '无')}")

        r = c.get(f"{BASE}/api/tasks/{task_id}/agents")
        agents = r.json()
        print(f"\nAgent 执行记录 ({len(agents)} 条):")
        total_tokens = 0
        for a in agents:
            tokens = a.get("token_usage") or 0
            total_tokens += tokens
            print(f"  {a['agent_type']:25s} {a['status']:10s} tokens={tokens}")
        print(f"\n总 token: {total_tokens}")

        # 假设
        r = c.get(f"{BASE}/api/tasks/{task_id}/hypotheses")
        hyps = r.json()
        if hyps:
            h = hyps[0]
            print(f"\n假设: {h.get('title', '')[:80]}")
            print(f"版本: {h.get('version')}")
            print(f"引用数: {len(h.get('references', []))}")
        else:
            print("\n假设: 暂无")


if __name__ == "__main__":
    main()
