"""测试 Qwen 真实模式调用（简单 prompt + 长 prompt 超时回退）。"""

import asyncio
import sys
import time

sys.path.insert(0, r"e:\CompertationsProjects\techSolution-Source\techSolution\zhice-shenyuan\backend")

from app.services.qwen_client import QwenClient, get_call_records


async def test_simple_chat():
    """测试简单 prompt 调用。"""
    print("=" * 60)
    print("[1/3] 测试简单 chat() 调用")
    client = QwenClient()
    print(f"模式: {client.mode}")

    start = time.time()
    text = await client.chat(
        prompt="请用一句话介绍断裂对碳酸盐岩储层的影响。",
        system="你是地质专家。",
        max_tokens=200,
    )
    elapsed = time.time() - start
    print(f"耗时: {elapsed:.2f}s")
    print(f"响应: {text[:200]}")
    print(f"调用记录数: {len(get_call_records())}")
    return elapsed


async def test_chat_json():
    """测试结构化 JSON 调用。"""
    print("\n" + "=" * 60)
    print("[2/3] 测试 chat_json() 调用")
    client = QwenClient()

    start = time.time()
    data = await client.chat_json(
        prompt='请输出一个 JSON 对象，包含字段 "title" 和 "summary"，'
        "title 为「断裂-热液耦合」，summary 为一句话总结。",
        system="你是结构化输出专家，必须输出有效 JSON。",
    )
    elapsed = time.time() - start
    print(f"耗时: {elapsed:.2f}s")
    print(f"keys: {list(data.keys()) if isinstance(data, dict) else 'N/A'}")
    print(f"title: {data.get('title', '') if isinstance(data, dict) else ''}")
    return elapsed


async def test_long_prompt_timeout():
    """测试长 prompt 超时回退（构造超长 prompt）。"""
    print("\n" + "=" * 60)
    print("[3/3] 测试长 prompt（应触发超时回退到 Mock）")
    client = QwenClient()

    # 构造超长 prompt（模拟 hypothesis_generator 的场景）
    long_evidence = "\n\n".join(
        f"[E{i}] 证据内容：" + ("a" * 500) for i in range(20)
    )
    prompt = (
        f"研究问题：深层碳酸盐岩储层甜点区预测\n\n"
        f"可用证据：\n{long_evidence}\n\n"
        "请生成科学假设，输出 JSON 格式。"
    )
    print(f"prompt 长度: {len(prompt)} 字符")

    start = time.time()
    text = await client.chat(prompt, max_tokens=4096)
    elapsed = time.time() - start
    print(f"耗时: {elapsed:.2f}s")
    print(f"响应前 200 字符: {text[:200]}")
    return elapsed


async def main():
    print("Qwen 真实模式调用测试")
    print("=" * 60)

    t1 = await test_simple_chat()
    t2 = await test_chat_json()
    t3 = await test_long_prompt_timeout()

    print("\n" + "=" * 60)
    print("测试汇总:")
    print(f"  简单 chat:        {t1:.2f}s")
    print(f"  chat_json:        {t2:.2f}s")
    print(f"  长 prompt 超时:   {t3:.2f}s")
    print(f"  调用记录总数:      {len(get_call_records())}")

    # 输出调用记录
    print("\n调用记录（前 5 条）:")
    for r in get_call_records()[:5]:
        print(f"  [{r.mode}] {r.timestamp} model={r.model} "
              f"tokens={r.token_usage} latency={r.latency_ms}ms "
              f"err={r.error or '无'}")


if __name__ == "__main__":
    asyncio.run(main())
