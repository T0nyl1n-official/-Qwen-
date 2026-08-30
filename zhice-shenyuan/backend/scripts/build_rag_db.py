"""RAG 知识库构建脚本。

从 knowledge_base/raw_papers/*.pdf 提取文本 → 切块 → HuggingFace 向量化 → FAISS 持久化。

移植自 Qwen_main/rag/build_rag_db.py，改为读取 app.config 配置，路径不硬编码。

用法（在 backend/ 目录下运行）::

    python -m scripts.build_rag_db

构建完成后，在设置面板将 RAG_ENABLED 设为 true，或在 .env 中设置 RAG_ENABLED=true，
重启后端即可启用知识库问答。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# 确保能 import app（当作为模块运行时）
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main() -> None:
    # 防断网：HuggingFace 镜像
    os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
    os.environ.setdefault("OMP_NUM_THREADS", "1")

    from app.config import get_settings

    settings = get_settings()

    # 路径配置（相对 backend/ 目录）
    backend_root = Path(__file__).resolve().parent.parent
    pdf_folder = backend_root / "knowledge_base" / "raw_papers"
    db_dir = settings.rag_faiss_abs

    print(f"[INFO] 项目根目录: {backend_root}")
    print(f"[INFO] PDF 源目录: {pdf_folder}")
    print(f"[INFO] FAISS 输出: {db_dir}")
    print(f"[INFO] Embedding 模型: {settings.rag_embed_model}")

    if not pdf_folder.exists():
        pdf_folder.mkdir(parents=True, exist_ok=True)
        print(f"[WARN] PDF 目录不存在，已创建: {pdf_folder}")
        print("       请将地质文献 PDF 放入该目录后重新运行本脚本。")
        return

    # 1. 读取 PDF 文献
    import glob

    pdf_files = sorted(glob.glob(str(pdf_folder / "*.pdf")))
    print(f"\n[1/4] 找到 {len(pdf_files)} 篇 PDF 文献")
    if not pdf_files:
        print("[WARN] 无 PDF 文件，请将地质文献 PDF 放入 knowledge_base/raw_papers/")
        return

    all_text = ""
    for pdf_path in pdf_files:
        try:
            import pdfplumber

            with pdfplumber.open(pdf_path) as pdf:
                for page in pdf.pages:
                    text = page.extract_text()
                    if text:
                        all_text += text + "\n"
            print(f"  - 解析完成: {Path(pdf_path).name}")
        except Exception as e:
            print(f"  - 解析失败 {Path(pdf_path).name}: {e}")

    if not all_text.strip():
        print("[ERROR] 所有 PDF 文本提取为空，无法构建索引")
        return
    print(f"[OK] PDF 文字提取完毕，共 {len(all_text)} 字符")

    # 2. 文本切块
    print("\n[2/4] 正在文本切块...")
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=800,
        chunk_overlap=150,
        separators=["\n\n", "\n", "。", "！", "？", "，", " "],
    )
    docs = text_splitter.create_documents([all_text])
    print(f"[OK] 切分完成，共 {len(docs)} 个文本块")

    # 3. 加载 Embedding 模型
    print(f"\n[3/4] 正在加载 Embedding 模型: {settings.rag_embed_model}")
    print("      （首次运行会下载模型，约 100MB，请耐心等待）")
    from langchain_huggingface import HuggingFaceEmbeddings

    embeddings = HuggingFaceEmbeddings(
        model_name=settings.rag_embed_model,
        model_kwargs={"device": "cpu"},
    )
    print("[OK] Embedding 模型加载完成")

    # 4. 写入 FAISS 数据库
    print(f"\n[4/4] 正在将数据写入 FAISS 数据库: {db_dir}")
    from langchain_community.vectorstores import FAISS

    db_dir.mkdir(parents=True, exist_ok=True)
    vectordb = FAISS.from_documents(docs, embeddings)
    vectordb.save_local(str(db_dir))
    print(f"[OK] FAISS 数据库已保存到 {db_dir}")
    print(f"\n[完成] 共索引 {len(docs)} 个文本块")
    print("下一步：在 .env 或设置面板设置 RAG_ENABLED=true，重启后端启用知识库问答")


if __name__ == "__main__":
    main()
