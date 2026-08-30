# 智策深源 — Qwen_main 集成与落地计划

## 目标

将 `Qwen_main/` 中的两个真实 AI 能力集成进现有前后端系统，替换 Mock/测试代替的实现：

1. **RAG 文献知识库问答**：用 Qwen_main 的 LangChain RAG（HuggingFace 本地 embedding `BAAI/bge-small-zh-v1.5` + FAISS + ChatTongyi）替换现有未被调用的自研 RAG 基础设施，并接入 `LiteratureMiningAgent`，让文献挖掘从"预设 evidence + qwen.chat 总结"升级为"知识库检索 + Qwen 生成"。
2. **CV 地震断层分割**：将 Qwen_main 的 PyTorch UNet 模型集成进图像解析流程，权重路径可配置，无权重时优雅降级。

## 现状分析（基于 Phase 1 探索）

### Qwen_main 模块（只有代码，无数据）

| 文件 | 职责 | 依赖 |
|------|------|------|
| `rag/rag_tool.py` | `GeologyRAGTool` 类：FAISS 加载 + HuggingFace embedding + ChatTongyi + LCEL chain | langchain-huggingface, langchain-community, langchain-core |
| `rag/rag_generation.py` | 脚本版 RAG（与 rag_tool 逻辑相同） | 同上 |
| `rag/agent_core.py` | LangChain ReAct Agent（@tool + ChatTongyi） | langchain-classic |
| `rag/build_rag_db.py` | 从 `knowledge_base/raw_papers/*.pdf` 构建 FAISS 索引到 `rag_faiss_db/` | pdfplumber, langchain-text-splitters |
| `cv/model.py` | UNet 网络定义（PyTorch） | torch |
| `cv/run_demo.py` | 加载 `best.pt` 权重 → 推理 → 输出 mask/probability/overlay/result.json | torch, Pillow, numpy |

**缺失数据**：`rag_faiss_db/`（FAISS 索引）、`knowledge_base/`（PDF 源）、`cv/best.pt`（模型权重）均不存在。

### 现有系统（zhice-shenyuan/backend）对应实现

| 模块 | 现状 | 集成动作 |
|------|------|----------|
| `app/rag/embedder.py` | Mock(hash伪向量) + 真实(DashScope API)，**未被任何 agent 调用** | 保留文件，新增 LangChain embedding 作为知识库专用 |
| `app/rag/vector_store.py` | FAISS IndexFlatIP + 内存回退，**未被调用** | 保留，不影响 |
| `app/rag/retriever.py` | index_file/retrieve，**从未被任何 agent 调用** | 保留，新增 LangChain RAG 服务并行存在 |
| `app/rag/chunker.py` | 按文件类型分块 | 保留（citation_checker/terminology 仍被 critic/geo_expert 使用） |
| `app/rag/citation_checker.py` | 被 `critic.py` 使用 | 保留不动 |
| `app/rag/terminology.py` | 被 `geo_expert.py` 使用 | 保留不动 |
| `app/services/qwen_client.py` | Mock/真实双模式(DashScope SDK)，完善 | 保留不动 |
| `app/parsers/image_parser.py` | Mock 预设 + Qwen-VL 真实 | **新增断层分割分支** |
| `app/agents/literature_mining.py` | 直接 qwen.chat + 预设 evidence，**无 RAG 检索** | **接入 LangChain RAG 检索** |
| `app/agents/graph.py` | LangGraph 编排：parse→...→literature_mining→... | 节点不变，literature_mining 内部增强 |
| `requirements.txt` | 有 faiss-cpu, sentence-transformers, dashscope | **新增** langchain 系列 + torch |

## 提议变更

### 变更 1：新增 LangChain RAG 服务（替换知识库问答能力）

**新建** `backend/app/services/rag_service.py`：
- 封装 Qwen_main `rag_tool.py` 的 `GeologyRAGTool` 逻辑为单例服务
- 接口：`async def query(question: str) -> str`（输入问题，返回基于知识库的解答）
- 接口：`async def retrieve(question: str, k: int = 3) -> list[dict]`（返回检索片段+分数）
- 懒加载：首次调用时初始化 FAISS + embedding 模型，避免启动阻塞
- 无知识库时（FAISS 索引不存在）返回空结果并记录警告，不阻断流程
- HuggingFace endpoint 镜像配置（`HF_ENDPOINT=https://hf-mirror.com`）写入，防断网
- 单例：`get_rag_service()` / `reset_rag_service()`

**新建** `backend/knowledge_base/raw_papers/.gitkeep`：
- PDF 文献存放目录（用户后续放入地质文献 PDF）

**新建** `backend/scripts/build_rag_db.py`（移植自 Qwen_main）：
- 读取 `knowledge_base/raw_papers/*.pdf` → pdfplumber 提取文本 → RecursiveCharacterTextSplitter 切块(800/150) → HuggingFaceEmbeddings 向量化 → FAISS 保存到 `data/rag_faiss_db/`
- 命令行入口：`python -m scripts.build_rag_db`
- 路径通过 config 配置，不硬编码 `../`

**修改** `backend/app/config.py`：
- 新增配置项：
  - `rag_enabled: bool = False`（默认关闭，有索引时手动开启）
  - `rag_faiss_dir: Path = data/rag_faiss_db`
  - `rag_embed_model: str = "BAAI/bge-small-zh-v1.5"`
  - `rag_top_k: int = 3`
  - `hf_endpoint: str = "https://hf-mirror.com"`
- `update_settings` 和 `_write_env_file` 补充这些字段

### 变更 2：LiteratureMiningAgent 接入 RAG 检索

**修改** `backend/app/agents/literature_mining.py`：
- `run()` 方法：当 `rag_enabled=True` 且知识库可用时，先调用 `rag_service.retrieve(research_question)` 获取知识库相关片段，将这些片段作为额外"文献证据"写入 Evidence 表（evidence_type="知识库检索"），再调用 qwen.chat 生成综合总结（prompt 中注入检索片段）
- 当 `rag_enabled=False` 或知识库不可用时，保持现有逻辑（预设 evidence 或上传 PDF 解析）
- 不破坏现有 `_extract_literature_summary` 和 `_save_evidence_from_pdfs` 流程

**修改** `backend/app/agents/base.py`（如需）：
- BaseAgent 已有 `self.qwen`，无需改动；RAG 服务通过 `get_rag_service()` 获取

### 变更 3：CV 断层分割集成（框架 + 权重接口）

**新建** `backend/app/services/fault_segmenter.py`：
- 移植 Qwen_main `cv/model.py`（UNet 定义）和 `cv/run_demo.py` 的推理逻辑
- 接口：`async def segment(image_path: str) -> dict`（返回 mask/probability/overlay 路径 + result.json）
- 权重路径从 config 读取，无权重时 `is_available=False`，`segment()` 返回 `{"available": False, "message": "未配置模型权重"}`
- 单例：`get_segmenter()` / 懒加载权重

**修改** `backend/app/parsers/image_parser.py`：
- `parse_image()` 新增逻辑：调用 `fault_segmenter` 尝试断层分割；若可用，将分割结果（fault_pixel_ratio、mask 路径）合并进返回 dict 的 `fault_segmentation` 字段；不可用时保持现有 Qwen-VL 逻辑
- 分割结果图像保存到 `storage/parsed/{file_id}_fault_*` 目录

**修改** `backend/app/config.py`：
- 新增配置项：
  - `fault_model_path: Path | None = None`（best.pt 路径，None=未配置）
  - `fault_device: str = "auto"`（auto/cpu/cuda）
  - `fault_threshold: float = 0.70`

### 变更 4：依赖与构建脚本

**修改** `backend/requirements.txt`：
- 新增：`langchain-huggingface>=0.1,<1.0`、`langchain-community>=0.3,<1.0`、`langchain-core>=0.3,<1.0`、`langchain-text-splitters>=0.3,<1.0`
- 新增：`torch>=2.2,<3.0`（CPU 版，`--index-url https://download.pytorch.org/whl/cpu` 在安装文档说明）
- pdfplumber、numpy、Pillow 已存在
- **不安装** `langchain-classic`（agent_core.py 的 ReAct Agent 暂不集成，仅用 LCEL chain）

**新建** `backend/scripts/README_RAG.md`（如用户需要）：
- RAG 知识库构建步骤说明（放 PDF → 运行 build_rag_db.py → 设置 rag_enabled=true）

### 变更 5：配置与 .env

**修改** `backend/.env.example` 和 `_write_env_file`：
- 补充 RAG/CV 配置段，与 .env.example 模板同步

### 变更 6：前端（最小化）

- 暂不新增前端页面；CV 分割结果通过现有图像解析结果在 Workspace 的 ReasoningChain/EvidenceChain 中展示
- 若需独立展示断层分割，后续迭代

## 假设与决策

1. **RAG embedding 用 HuggingFace 本地模型**（BAAI/bge-small-zh-v1.5），而非现有 DashScope API embedding —— 这是 Qwen_main 的原始设计，本地运行无需额外 API 调用，符合比赛"保留本地能力"诉求。首次运行会下载模型(~100MB)。
2. **不删除现有 app/rag/embedder.py/vector_store.py/retriever.py** —— 它们虽未被调用，但 chunker/citation_checker/terminology 仍被使用，删除会破坏 critic/geo_expert。保留不动，新增 LangChain 服务并行存在。
3. **CV 权重 best.pt 当前不存在**，集成框架并留接口。`fault_model_path=None` 时 `is_available=False`，parse_image 自动降级到 Qwen-VL。用户提供 best.pt 后设置路径即可启用。
4. **知识库 PDF 暂无**，rag_enabled 默认 False。用户提供 PDF 并运行 build_rag_db.py 后在设置面板开启。literature_mining 在 rag 关闭时保持现有逻辑不变。
5. **不集成 agent_core.py 的 ReAct Agent** —— 现有系统已有 LangGraph 多智能体编排，重复引入 ReAct Agent 会造成架构混乱。仅集成 LCEL RAG chain。
6. **torch 用 CPU 版** —— 避免下载巨大 CUDA 包；如用户有 GPU 可自行安装 CUDA 版。

## 验证步骤

1. **依赖安装**：`pip install -r requirements.txt`（torch CPU 版单独安装），确认 langchain 系列可 import
2. **RAG 服务单元测试**：无 FAISS 索引时 `get_rag_service().query()` 返回空+警告，不抛异常
3. **RAG 端到端**：放入示例 PDF → 运行 `build_rag_db.py` → 确认 `data/rag_faiss_db/` 生成 → 设置 `rag_enabled=true` → 启动任务 → literature_mining 的 evidence 中出现 `evidence_type="知识库检索"` 的条目
4. **CV 服务单元测试**：`fault_model_path=None` 时 `get_segmenter().is_available == False`，`segment()` 返回降级提示
5. **CV 端到端**：放入 best.pt → 设置路径 → 上传地震剖面图 → parse_image 返回含 `fault_segmentation` 字段
6. **回归测试**：rag_enabled=False + 无 best.pt 时，现有任务流程与之前完全一致，无回归
7. **前端验证**：启动前后端，运行任务，确认 SSE 事件流正常、literature_mining 输出包含知识库证据
