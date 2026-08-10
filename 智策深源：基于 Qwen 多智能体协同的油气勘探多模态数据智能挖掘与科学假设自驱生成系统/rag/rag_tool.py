import os

os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
os.environ["OMP_NUM_THREADS"] = "1"

from langchain_huggingface import HuggingFaceEmbeddings
from langchain_community.vectorstores import FAISS
from langchain_community.chat_models import ChatTongyi
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnablePassthrough
from langchain_core.output_parsers import StrOutputParser


class GeologyRAGTool:
    def __init__(self):
        print("正在初始化地质知识库 RAG 工具...")
        db_persist_dir = "../rag_faiss_db"
        embeddings = HuggingFaceEmbeddings(
            model_name="BAAI/bge-small-zh-v1.5",
            model_kwargs={'device': 'cpu'}
        )
        self.vectordb = FAISS.load_local(db_persist_dir, embeddings, allow_dangerous_deserialization=True)
        self.retriever = self.vectordb.as_retriever(search_kwargs={"k": 3})

        self.llm = ChatTongyi(model="qwen-turbo", temperature=0.1)

        self.prompt = ChatPromptTemplate.from_template("""你是一位资深的油气勘探与地质学专家。
请你严格基于以下提供的【文献参考资料】来回答问题。
如果文献中没有相关信息，请明确回答“根据当前文献资料，证据不足”。禁止凭空捏造。

【文献参考资料】：
{context}

【用户提问】：
{question}

请给出结构清晰、专业严谨的解答：""")

        def format_docs(docs):
            return "\n\n".join(doc.page_content for doc in docs)

        self.chain = (
                {"context": self.retriever | format_docs, "question": RunnablePassthrough()}
                | self.prompt
                | self.llm
                | StrOutputParser()
        )

    def run(self, query: str) -> str:
        """对外暴露的统一接口：输入地质问题，返回 Qwen 基于文献生成的解答"""
        return self.chain.invoke(query)


# 测试代码
if __name__ == "__main__":
    tool = GeologyRAGTool()
    answer = tool.run("四川盆地龙马溪组页岩气富集的主要控制因素和有机质演化特征是什么？")
    print(answer)
