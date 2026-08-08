"""测试 Qwen API 连通性。"""
import os
import sys
import time

# 设置环境变量
os.environ["DASHSCOPE_API_KEY"] = "sk-ws-H.EHYDPPP.tp1v.MEUCIQDPWFYhP4H8nIjDyxJ3IeR4-zEuWqRSJ19ViZ4FF_QVSQIgXQWokGh3qjroE1x_taO4X9mg4IMjsEQfFrVi48_2bZk"

import dashscope
from dashscope import Generation

dashscope.api_key = os.environ["DASHSCOPE_API_KEY"]

print(f"dashscope version: {dashscope.__version__ if hasattr(dashscope, '__version__') else 'unknown'}")
print(f"api_key set: {bool(dashscope.api_key)}")
print()

# 测试简单调用
print("测试 1: 简短对话（max_tokens=100）...")
start = time.time()
try:
    response = Generation.call(
        model="qwen-max",
        messages=[{"role": "user", "content": "你好，请用一句话介绍碳酸盐岩储层。"}],
        max_tokens=100,
        result_format="message",
    )
    elapsed = time.time() - start
    print(f"  耗时: {elapsed:.1f}s")
    print(f"  status_code: {response.status_code}")
    if response.status_code == 200:
        text = response.output.choices[0].message.content
        tokens = response.usage.total_tokens
        print(f"  tokens: {tokens}")
        print(f"  response: {text[:200]}")
    else:
        print(f"  error code: {response.code}")
        print(f"  error msg: {response.message}")
except Exception as e:
    elapsed = time.time() - start
    print(f"  耗时: {elapsed:.1f}s")
    print(f"  EXCEPTION: {type(e).__name__}: {e}")

print()

# 测试长文本生成（模拟假设生成）
print("测试 2: JSON 格式假设生成（max_tokens=2048）...")
start = time.time()
try:
    prompt = (
        "请生成一个油气勘探科学假设，严格输出以下 12 个字段的 JSON 对象：\n"
        "title, problem_statement, rationale, technical_details, datasets, "
        "source, target, paper_title, paper_abstract, methods, experiments, results\n"
        "主题：断裂-热液-溶蚀耦合控制深层碳酸盐岩优质储层发育"
    )
    response = Generation.call(
        model="qwen-max",
        messages=[{"role": "user", "content": prompt}],
        max_tokens=2048,
        temperature=0.3,
        result_format="message",
    )
    elapsed = time.time() - start
    print(f"  耗时: {elapsed:.1f}s")
    print(f"  status_code: {response.status_code}")
    if response.status_code == 200:
        text = response.output.choices[0].message.content
        tokens = response.usage.total_tokens
        print(f"  tokens: {tokens}")
        print(f"  response length: {len(text)} chars")
        print(f"  response preview: {text[:300]}")
    else:
        print(f"  error code: {response.code}")
        print(f"  error msg: {response.message}")
except Exception as e:
    elapsed = time.time() - start
    print(f"  耗时: {elapsed:.1f}s")
    print(f"  EXCEPTION: {type(e).__name__}: {e}")
