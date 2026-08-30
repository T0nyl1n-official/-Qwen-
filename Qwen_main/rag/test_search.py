import os
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
os.environ["OMP_NUM_THREADS"] = "1"

from langchain_huggingface import HuggingFaceEmbeddings
# 【修改点】：使用 FAISS
from langchain_community.vectorstores import FAISS

# FAISS on Windows may fail on non-ASCII paths; this is an ASCII junction to knowledge_base\faiss_db.
db_persist_dir = "../rag_faiss_db"

print("正在加载向量数据库与模型...")
embeddings = HuggingFaceEmbeddings(
    model_name="BAAI/bge-small-zh-v1.5",
    model_kwargs={'device': 'cuda'}
)

# 【关键修改】：加载 FAISS 数据库，allow_dangerous_deserialization 是标准安全设置
vectordb = FAISS.load_local(
    db_persist_dir,
    embeddings,
    allow_dangerous_deserialization=True
)

query = "四川盆地龙马溪组页岩气富集的主要控制因素和有机质演化特征是什么？"

print(f"\n[检索提问]: {query}")
print("正在从 FAISS 数据库中匹配最相关的论文片段...\n")

results = vectordb.similarity_search(query, k=3)

for i, doc in enumerate(results):
    print(f"================== 匹配片段 {i+1} ==================")
    print(doc.page_content.strip())
    print("\n")
