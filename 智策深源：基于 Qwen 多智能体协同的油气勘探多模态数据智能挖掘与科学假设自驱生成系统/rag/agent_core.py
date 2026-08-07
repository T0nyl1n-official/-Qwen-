import os

# 防断网配置
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
os.environ["OMP_NUM_THREADS"] = "1"

from langchain_core.tools import tool
from langchain_classic.agents import initialize_agent, AgentType
from langchain_community.chat_models import ChatTongyi
from rag_tool import GeologyRAGTool

# 1. 实例化你封装好的 RAG 知识库
print("正在加载知识库与模型...")
rag_tool_instance = GeologyRAGTool()

# 2. 定义 Agent 的大脑 (千问模型)
llm = ChatTongyi(model="qwen-turbo", temperature=0.1)


# 3. 使用 @tool 装饰器定义技能（新版最稳的方式）
@tool
def geology_knowledge_base(query: str) -> str:
    """这是一个专业的油气地质学文献知识库。当你需要回答关于页岩气富集、油气勘探、龙马溪组等具体地质问题时，必须且只能调用这个工具获取信息。"""
    return rag_tool_instance.run(query)


# 4. 把技能装备给 Agent
tools = [geology_knowledge_base]

# 5. 初始化具备推理能力 (ReAct) 的 Agent
agent = initialize_agent(
    tools=tools,
    llm=llm,
    agent=AgentType.CHAT_ZERO_SHOT_REACT_DESCRIPTION,
    verbose=True,
    handle_parsing_errors=True
)

if __name__ == "__main__":
    print("\n================ 开始测试 Agent 自主思考 ================\n")
    user_query = "你好！系统里的 CV 模块刚刚识别了一张岩心图片。为了生成完整的假设，请你先帮我查阅一下资料，总结四川盆地龙马溪组页岩气的富集因素有哪些？"

    # 使用符合最新 LangChain 规范的 .invoke 替代 .run
    response = agent.invoke({"input": user_query})

    print("\n================ Agent 最终提交的报告 ================\n")
    print(response["output"])
