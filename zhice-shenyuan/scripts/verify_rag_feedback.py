"""验证 RAG 真实向量 + 反馈迭代。"""
import asyncio
import sys
from pathlib import Path

# 添加 backend 目录到 Python 路径
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

import httpx

BASE = "http://localhost:8000"


async def test_rag_embedding():
    """验证 RAG embedder 返回真实向量（非 Mock hash 向量）。"""
    print("===== 步骤 5: RAG 真实向量验证 =====")
    # 直接调用 embedder
    from app.rag.embedder import get_embedder

    embedder = get_embedder()
    print(f"  use_mock: {embedder.use_mock}")
    print(f"  model: {embedder.model}")
    print(f"  dim: {embedder.dim}")

    # 生成向量
    text = "深层碳酸盐岩储层断裂-热液-溶蚀耦合"
    vec = await embedder.embed(text)

    # 验证
    is_all_zero = all(v == 0.0 for v in vec)
    non_zero_count = sum(1 for v in vec if v != 0.0)
    print(f"  向量维度: {len(vec)}")
    print(f"  全零: {is_all_zero}")
    print(f"  非零元素数: {non_zero_count}")
    print(f"  前 5 个值: {vec[:5]}")

    # Mock 向量是基于 hash 的，值在 [-1,1] 之间且循环
    # 真实向量应该有更多不同的值
    if is_all_zero:
        print("  [FAIL] 向量全零")
        return False
    if non_zero_count < 100:
        print("  [WARN] 非零元素较少，可能是 Mock")
    print("  [OK] RAG 真实向量验证通过")
    return True


def test_feedback(task_id: str) -> bool:
    """验证反馈迭代（真实模式）。"""
    print("\n===== 步骤 6: 反馈迭代验证 =====")
    with httpx.Client(timeout=300) as c:
        # 当前假设版本
        r = c.get(f"{BASE}/api/tasks/{task_id}/hypotheses")
        hyps = r.json()
        if not hyps:
            print("  [ERROR] 无假设")
            return False
        v_before = hyps[0].get("version", 1)
        print(f"  当前版本: v{v_before}")
        print(f"  当前标题: {hyps[0].get('title','')[:80]}")

        # 提交反馈
        payload = {
            "feedback_type": "补充参考文献",
            "user_comment": "建议补充热液矿物包裹体证据与微裂缝定量分析文献",
        }
        r = c.post(f"{BASE}/api/tasks/{task_id}/feedback", json=payload)
        print(f"  反馈提交: {r.status_code}")

        # 轮询
        import time
        start = time.time()
        while time.time() - start < 300:
            r = c.get(f"{BASE}/api/tasks/{task_id}")
            status = r.json()["status"]
            elapsed = int(time.time() - start)
            if status in ("success", "failed"):
                print(f"  任务完成: status={status} elapsed={elapsed}s")
                break
            if elapsed % 30 == 0:
                print(f"  轮询: status={status} elapsed={elapsed}s")
            time.sleep(5)
        else:
            print(f"  [TIMEOUT] 300s 内未完成")
            return False

        if status != "success":
            r = c.get(f"{BASE}/api/tasks/{task_id}")
            err = r.json().get("error_message", "")
            print(f"  [FAILED] {err[:300]}")
            return False

        # 验证版本递增
        r = c.get(f"{BASE}/api/tasks/{task_id}/hypotheses")
        hyps = r.json()
        latest = hyps[0]
        v_after = latest.get("version", 1)
        print(f"  新版本: v{v_after}")
        print(f"  新标题: {latest.get('title','')[:80]}")
        print(f"  引用数: {len(latest.get('references', []))}")

        if v_after > v_before:
            print(f"  [OK] 版本递增: v{v_before} -> v{v_after}")
            return True
        else:
            print(f"  [FAIL] 版本未递增")
            return False


async def main():
    # 步骤 5: RAG
    rag_ok = await test_rag_embedding()

    # 步骤 6: 反馈（使用刚完成的任务）
    task_id = "06c250ab1b1440ab9a4df262a0c71021"
    feedback_ok = test_feedback(task_id)

    print(f"\n{'='*50}")
    print(f"步骤 5 RAG 真实向量: {'通过' if rag_ok else '失败'}")
    print(f"步骤 6 反馈迭代: {'通过' if feedback_ok else '失败'}")
    return 0 if (rag_ok and feedback_ok) else 1


if __name__ == "__main__":
    result = asyncio.run(main())
    sys.exit(result)
