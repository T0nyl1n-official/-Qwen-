import os
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"

import glob
import pdfplumber
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_huggingface import HuggingFaceEmbeddings
# 【修改点】：换成极其稳定的 FAISS
from langchain_community.vectorstores import FAISS

# 1. 精确配置你的项目路径
pdf_folder = "../knowledge_base/raw_papers"
# 文件夹名字改为 faiss_db
# FAISS on Windows may fail on non-ASCII paths; this is an ASCII junction to knowledge_base\faiss_db.
db_persist_dir = "../rag_faiss_db"

# 2. 读取文献
def load_all_pdfs(folder_path):
    all_text = ""
    pdf_files = glob.glob(os.path.join(folder_path, "*.pdf"))
    print(f"找到 {len(pdf_files)} 篇 PDF 文献，开始解析...")
    for pdf_path in pdf_files:
        try:
            with pdfplumber.open(pdf_path) as pdf:
                for page in pdf.pages:
                    text = page.extract_text()
                    if text:
                        all_text += text + "\n"
        except Exception as e:
            print(f"解析 {pdf_path} 时出错: {e}")
    return all_text

raw_text = load_all_pdfs(pdf_folder)
print("PDF 文字提取完毕！")

# 3. 文本切块
print("正在进行文本切块...")
text_splitter = RecursiveCharacterTextSplitter(chunk_size=800, chunk_overlap=150, separators=["\n\n", "\n", "。", "！", "？", "，", " "])
docs = text_splitter.create_documents([raw_text])
print(f"切分完成，共生成了 {len(docs)} 个文本块！")

# 4. 加载模型
print("正在加载 Embedding 模型...")
embeddings = HuggingFaceEmbeddings(
    model_name="BAAI/bge-small-zh-v1.5",
    model_kwargs={'device': 'cuda'}
)

# 5. 写入 FAISS 数据库
print("正在将数据写入极其稳定的 FAISS 数据库...")
vectordb = FAISS.from_documents(docs, embeddings)
# 保存到本地
vectordb.save_local(db_persist_dir)
print(f"大功告成！FAISS 数据库已成功保存。")
