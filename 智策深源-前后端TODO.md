# 智策深源：前后端开发 TODO

题目：智策深源：基于 Qwen 多智能体协同的油气勘探多模态数据智能挖掘与科学假设自驱生成系统

目标：围绕油气勘探场景，构建一个基于 Qwen / 阿里云百炼的 AI Scientist 原型，实现“多模态数据与文献输入 -> 多智能体协同分析 -> 科学假设生成 -> 研究计划输出 -> 人在回路迭代”的闭环。

---

## 一、整体系统怎么做

### 1. 推荐技术路线

- 前端：Vue 3 + Vite + TypeScript（推荐），UI 库使用 Element Plus，状态管理使用 Pinia，图表使用 ECharts。重点是演示效果稳定、交互流程清晰。
- 后端：Python FastAPI，适合接入 Qwen API、做文件解析、数据处理、多智能体调度。
- 模型：必须接入国产开源大模型 Qwen，比赛要求通过阿里云百炼平台调用模型 API，并保留调用凭证或截图。
- 多智能体框架：可自研轻量 Agent 编排，也可使用 LangGraph / AutoGen / CrewAI。为了比赛可控，推荐 FastAPI + LangGraph 或自研状态机。
- 数据存储：SQLite / PostgreSQL 存任务、文献、结果；MinIO / 本地文件夹存上传的 PDF、CSV、图片、地震剖面图等文件。
- 向量检索：FAISS / Milvus / Elasticsearch，存文献与地质知识片段，用于 RAG 检索。
- 可视化：ECharts / Plotly，用于地震属性、测井曲线、异常点、假设评分、证据链展示。

### 2. 核心业务闭环

1. 用户上传油气勘探相关数据：文献 PDF、地震剖面图、测井数据 CSV、地层信息、历史勘探报告。
2. 后端进行数据解析：文本抽取、表格解析、图像理解、测井曲线特征提取、地震属性识别。
3. 多智能体协同处理：文献挖掘 Agent、数据分析 Agent、地质知识 Agent、假设生成 Agent、批判审稿 Agent、实验设计 Agent。
4. Qwen 结合检索证据生成标准化《科学假设与研究计划》。
5. 前端展示：问题、证据链、推理链、假设、验证方案、参考文献、可信度评分。
6. 用户人在回路修改方向，系统进行多轮辩论与迭代。
7. 导出 PDF / Markdown / Word，用于比赛技术方案和演示。

---

## 二、前端应该怎么弄

### 前端定位

前端不是普通聊天页面，而是“油气勘探 AI Scientist 工作台”。重点展示多模态输入、多智能体协作过程、证据链、推理链和最终科研假设。

### 前端页面 TODO

- [ ] 建立前端项目：Vue 3 + Vite + TypeScript
- [ ] 设计首页：展示系统名称、项目题目、能力介绍、比赛亮点。
- [ ] 设计工作台页面：左侧输入数据，中间智能体流程，右侧结果输出。
- [ ] 设计数据上传模块：支持 PDF、CSV、TXT、PNG、JPG、SEG-Y 元数据说明文件。
- [ ] 设计任务配置模块：用户选择研究方向，例如储层预测、油气藏识别、甜点区预测、异常地质体识别、勘探风险评估。
- [ ] 设计研究问题输入框：用户输入待研究问题，例如“某盆地深层碳酸盐岩储层发育主控因素是什么”。
- [ ] 设计多智能体流程可视化：显示文献挖掘、数据分析、地质解释、假设生成、批判评审、实验设计等 Agent 的运行状态。
- [ ] 设计证据链展示区：展示每条假设引用的文献、数据片段、图表来源，避免虚构引用。
- [ ] 设计推理链展示区：展示从事实到假设的归纳、演绎和类比推理过程。
- [ ] 设计多模态结果展示：支持测井曲线图、地震属性热力图、异常点分布图、地层对比图。
- [ ] 设计假设卡片：每个假设展示标题、创新性、可验证性、数据支撑、风险点、评分。
- [ ] 设计《科学假设与研究计划》详情页，严格包含比赛要求字段：Problem Statement、Rationale、Technical Details、Datasets、Source、Target、Paper Title、Paper Abstract、Methods、Experiments、Results、References。
- [ ] 设计人在回路交互：用户可以要求“更偏地质机制”“更偏工程验证”“提高创新性”“补充参考文献”“重新设计实验”。
- [ ] 设计 Agent 辩论页面：展示支持方、反对方、方法学审查方对假设的讨论。
- [ ] 设计导出功能：导出 Markdown、PDF、JSON。
- [ ] 设计演示模式：一键加载示例数据并自动跑完整流程，适合比赛现场展示。
- [ ] 适配移动端和大屏端：保证答辩投屏时清晰可读。

### 前端接口 TODO

- [ ] 对接登录接口，可先做简单本地用户或免登录演示模式。
- [ ] 对接文件上传接口 `/api/files/upload`。
- [ ] 对接任务创建接口 `/api/tasks`。
- [ ] 对接任务状态接口 `/api/tasks/{task_id}`。
- [ ] 对接 Agent 运行日志接口 `/api/tasks/{task_id}/events`，推荐使用 SSE 实时推送。
- [ ] 对接假设结果接口 `/api/tasks/{task_id}/hypotheses`。
- [ ] 对接研究计划接口 `/api/tasks/{task_id}/report`。
- [ ] 对接用户反馈迭代接口 `/api/tasks/{task_id}/feedback`。
- [ ] 对接导出接口 `/api/tasks/{task_id}/export`。

### 前端演示重点

- [ ] 首页突出“国产 Qwen + 多智能体 + 油气勘探 + 多模态 + 科学假设生成”。
- [ ] 工作台突出“从数据到假设”的完整闭环，不要只做聊天框。
- [ ] 结果页突出“真实参考文献、可验证实验、清晰证据链”。
- [ ] 演示视频建议流程：上传示例数据 -> 启动智能体 -> 展示推理过程 -> 生成假设 -> 人在回路迭代 -> 导出研究计划。

---

## 三、后端应该怎么弄

### 后端定位

后端是整个系统的核心，负责文件处理、数据抽取、Qwen 调用、多智能体协作、RAG 检索、科学假设生成和结果持久化。

### 后端基础 TODO

- [ ] 建立后端项目：Python + FastAPI。
- [ ] 配置环境变量：`DASHSCOPE_API_KEY` 或百炼平台 Qwen API Key。
- [ ] 封装 Qwen 调用模块：统一处理 prompt、流式输出、错误重试、调用日志。
- [ ] 建立数据库模型：User、Project、File、Task、AgentRun、Evidence、Hypothesis、Report。
- [ ] 建立文件存储目录：保存上传文件、解析结果、导出报告。
- [ ] 建立统一任务队列：简单版本可用 BackgroundTasks，进阶版本可用 Celery / Redis Queue。
- [ ] 建立 SSE 或 WebSocket 推送：实时返回 Agent 运行状态给前端。
- [ ] 建立日志系统：记录每次模型调用、输入摘要、输出摘要、token 消耗、错误信息。

### 数据解析 TODO

- [ ] PDF 文献解析：提取标题、作者、摘要、正文、参考文献。
- [ ] CSV / Excel 解析：读取测井曲线、地层参数、孔隙度、渗透率、含油气性等字段。
- [ ] 图片解析：接入 Qwen-VL 或视觉模型，识别地震剖面图、地质图、测井图中的关键信息。
- [ ] 文本报告解析：抽取盆地、层系、岩性、构造、储层、烃源岩、盖层、圈闭等实体。
- [ ] 数据质量检查：识别缺失值、异常值、单位不一致、字段命名混乱。
- [ ] 数据标准化：统一字段名称和单位，例如深度、孔隙度、渗透率、声波时差、伽马值。

### 知识库与 RAG TODO

- [ ] 建立油气勘探术语表：盆地、烃源岩、储层、盖层、圈闭、运移、保存条件、甜点区等。
- [ ] 建立文献分块策略：按章节、段落、图表说明切分。
- [ ] 建立 embedding 生成流程：对文献片段、报告片段、数据说明生成向量。
- [ ] 建立向量数据库：FAISS 适合原型，Milvus 适合进阶展示。
- [ ] 建立检索接口：根据研究问题检索相关文献、数据和历史案例。
- [ ] 建立引用校验：每条生成结论必须绑定真实来源片段。

### 多智能体 TODO

- [ ] 设计 Orchestrator 总控 Agent：负责任务拆解、调度各 Agent、汇总结果。
- [ ] 设计 Literature Mining Agent：负责文献挖掘、事实提取、参考文献整理。
- [ ] 设计 Data Profiling Agent：负责多模态数据清洗、统计分析、异常识别。
- [ ] 设计 Geo Expert Agent：负责地质机制解释，例如成藏条件、储层发育、构造控制。
- [ ] 设计 Hypothesis Generator Agent：负责生成初始科学假设。
- [ ] 设计 Critic Agent：负责审查假设是否自洽、是否虚构引用、是否可验证。
- [ ] 设计 Experiment Designer Agent：负责设计验证实验、基线方法和评估指标。
- [ ] 设计 Report Writer Agent：负责生成比赛要求格式的《科学假设与研究计划》。
- [ ] 设计 Human Feedback Agent：根据用户反馈进行二次迭代。

### 科学假设输出 TODO

- [ ] 输出 Problem Statement：明确油气勘探中的具体局限。
- [ ] 输出 Rationale：说明从事实到假设的逻辑链条。
- [ ] 输出 Technical Details：列出验证所需技术，例如地震属性分析、测井解释、机器学习、图神经网络、贝叶斯推断等。
- [ ] 输出 Datasets：说明使用的真实合规数据来源。
- [ ] 输出 Source：列出假设推演依据的历史数据和文献证据。
- [ ] 输出 Target：列出后续验证需要采集的数据特征。
- [ ] 输出 Paper Title：生成学术化论文标题。
- [ ] 输出 Paper Abstract：生成背景、方法、预期结果完整摘要。
- [ ] 输出 Methods：生成具体实施步骤、模型架构或实验流程。
- [ ] 输出 Experiments：生成 Baselines 和 Metrics。
- [ ] 输出 Results：给出初步可行性验证、公式推导或小样本实验结果。
- [ ] 输出 References：只允许真实文献，禁止模型虚构。

### 后端接口 TODO

- [ ] `POST /api/files/upload`：上传文件。
- [ ] `GET /api/files/{file_id}`：获取文件信息。
- [ ] `POST /api/projects`：创建研究项目。
- [ ] `POST /api/tasks`：创建 AI Scientist 分析任务。
- [ ] `GET /api/tasks/{task_id}`：查询任务状态。
- [ ] `GET /api/tasks/{task_id}/events`：实时返回 Agent 事件流。
- [ ] `GET /api/tasks/{task_id}/evidence`：返回证据链。
- [ ] `GET /api/tasks/{task_id}/hypotheses`：返回候选科学假设。
- [ ] `POST /api/tasks/{task_id}/feedback`：提交用户反馈并触发迭代。
- [ ] `GET /api/tasks/{task_id}/report`：返回最终研究计划。
- [ ] `GET /api/tasks/{task_id}/export?format=pdf`：导出报告。

---

## 四、建议项目目录

```text
zhice-shenyuan/
  frontend/                      # Vue 3 + Vite + TypeScript
    src/
      views/                     # 页面（Vue3 约定用 views/ 而非 pages/）
      components/
      components/charts/          # ECharts 图表组件
      api/                       # Axios 接口封装
      stores/                    # Pinia 状态管理（Vue3 约定用 stores/）
      router/                    # Vue Router
      types/                    # TypeScript 类型定义
      utils/                    # 工具函数（SSE 客户端等）
      layouts/                  # 布局组件
    vite.config.ts
    tsconfig.json
  backend/
    app/
      main.py                   # FastAPI 入口
      config.py                 # 配置（Pydantic Settings）
      api/                      # 路由（files/tasks/events/hypotheses/report/feedback）
      models/                   # SQLAlchemy 数据模型
      services/                 # 业务服务（qwen_client/task_runner/exporter/scorer）
      agents/                   # 多智能体（base/literature_mining/hypothesis_generator/report_writer 等）
      rag/                      # 检索增强（terminology/chunker/embedder/vector_store/retriever/citation_checker）
      parsers/                  # 数据解析（pdf/csv/image/text）
      schemas/                  # Pydantic 请求/响应模型
      storage/                  # 文件存储抽象
    data/                       # SQLite 数据库文件
    exports/                    # 导出报告输出
    experiments/                # 可复现实验脚本（第 3 阶段）
  docs/
    technical方案.md
    demo脚本.md
  examples/
    sample_literature/          # 示例文献 PDF
    sample_well_log.csv
    sample_seismic.png
    sample_basin_context.txt
    mock_hypothesis.json
```

---

## 五、优先级开发计划

### 第 1 阶段：最小可演示版本

- [ ] 前端完成首页、工作台、上传区、结果页。
- [ ] 后端完成 FastAPI 项目、Qwen 调用、文件上传、任务创建。
- [ ] 实现 PDF 文献解析和 CSV 测井数据解析。
- [ ] 实现 3 个核心 Agent：文献挖掘、假设生成、报告生成。
- [ ] 生成符合比赛字段的研究计划。
- [ ] 准备一套油气勘探示例数据，确保演示稳定。

### 第 2 阶段：比赛增强版本

- [ ] 增加 RAG 知识库和真实引用校验。
- [ ] 增加数据分析 Agent 和地质专家 Agent。
- [ ] 增加多智能体运行过程可视化。
- [ ] 增加人在回路反馈迭代。
- [ ] 增加 ECharts / Plotly 图表展示。
- [ ] 增加 PDF / Markdown 导出。

### 第 3 阶段：冲奖版本

- [ ] 接入 Qwen-VL 处理地震剖面图、地质图、测井图。
- [ ] 实现 Agent 辩论与 Critic 审查机制。
- [ ] 增加假设评分体系：创新性、可验证性、证据强度、应用潜力。
- [ ] 增加实验设计自动生成：Baselines、Metrics、验证路径。
- [ ] 增加可复现实验脚本和示例结果。
- [ ] 完成 10 分钟演示视频脚本和答辩 PPT 素材。

---

## 六、比赛评分对应关系

- 科学价值 40 分：重点靠油气勘探问题选得准、假设有创新性、验证方案可落地。
- 技术深度 30 分：重点靠 Qwen 多智能体协作、多模态数据处理、RAG 引用校验、Agent 辩论。
- 应用潜力 30 分：重点靠真实油气勘探场景、论文或专利转化潜力、代码和结果可复现。

---

## 七、建议先做的 Demo 场景

推荐 Demo 主题：深层碳酸盐岩储层甜点区预测的科学假设生成。

输入数据：

- 3 到 5 篇真实文献 PDF。
- 一份测井 CSV 示例数据。
- 一张地震剖面图或地质解释图。
- 一段人工整理的盆地背景说明。

输出假设示例：

- 某区深层碳酸盐岩优质储层发育可能受“断裂-热液流体-溶蚀改造”耦合控制。
- 高伽马异常与裂缝发育带空间重合可能指示有利储集空间。
- 构造转换带附近的微裂缝网络可能提升储层渗流能力，是甜点区预测的重要约束。

---

## 八、最关键注意事项

- 必须使用 Qwen / 千问，并通过阿里云百炼平台调用，保留截图。
- 参考文献不能虚构，只从上传文献或公开 DOI 数据中引用。
- 前端一定要展示多智能体流程，否则技术深度不明显。
- 结果一定要严格符合比赛要求的标准字段。
- 不要只做聊天机器人，要做“科研假设生成系统”。
- 演示必须稳定，建议准备固定示例数据和缓存结果。
