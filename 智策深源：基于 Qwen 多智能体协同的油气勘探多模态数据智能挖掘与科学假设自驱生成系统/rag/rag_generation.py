import os
# 防断网和防死锁配置
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
os.environ["OMP_NUM_THREADS"] = "1"

from langchain_huggingface import HuggingFaceEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_community.chat_models import ChatTongyi
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnablePassthrough
from langchain_core.output_parsers import StrOutputParser

# 1. 加载你的本地 FAISS 数据库
db_persist_dir = "../rag_faiss_db"
print("正在加载向量数据库与 Embedding 模型...")
embeddings = HuggingFaceEmbeddings(
    model_name="BAAI/bge-small-zh-v1.5",
    model_kwargs={'device': 'cpu'}
)
vectordb = FAISS.load_local(db_persist_dir, embeddings, allow_dangerous_deserialization=True)

# 2. 构造检索器 (Retriever)，设置每次找 3 篇最相关的片段
retriever = vectordb.as_retriever(search_kwargs={"k": 3})

# 3. 初始化千问大模型
# 这里使用的是 qwen-turbo（速度快，便宜），你也可以换成更强的 qwen-plus 或 qwen-max
llm = ChatTongyi(
    model="qwen-turbo",
    temperature=0.1 # 温度设得非常低，目的是让模型回答严谨，拒绝胡编乱造（幻觉）
)

# 4. 设计地质专家的 Prompt（提示词模板）
prompt_template = """你是一位资深的油气勘探与地质学专家。
请你严格基于以下提供的【文献参考资料】来回答问题。
如果文献中没有相关信息，请明确回答“根据当前文献资料，证据不足”。禁止凭空捏造。

【文献参考资料】：
{context}

【用户提问】：
{question}

请给出结构清晰、专业严谨的解答："""

prompt = ChatPromptTemplate.from_template(prompt_template)

# 5. 格式化检索到的文档（把三段文本拼在一起）
def format_docs(docs):
    return "\n\n".join(doc.page_content for doc in docs)

# 6. 搭建完整的 RAG 链 (LangChain LCEL 语法)
# 这行代码的意思是：先把问题交给检索器找资料 -> 把资料和问题塞进模板 -> 交给千问模型 -> 输出最终文字
rag_chain = (
    {"context": retriever | format_docs, "question": RunnablePassthrough()}
    | prompt
    | llm
    | StrOutputParser()
)

# 7. 开始提问并生成最终的科学解答！
query = "四川盆地龙马溪组页岩气富集的主要控制因素和有机质演化特征是什么？"
print(f"\n[用户提问]: {query}")
print("检索完毕，正在呼叫 Qwen 大模型生成专业解答中...\n")

response = rag_chain.invoke(query)
print("================== Qwen 专家生成的科学结论 ==================")
print(response)
