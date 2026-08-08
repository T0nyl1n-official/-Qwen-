# 智策深源 · 真实模式教学流程手册（Real-Mode Runbook）

> 本手册面向"国产 GPU+大模型创新大赛"现场演示与教学复盘，覆盖从环境启动、真实 Qwen 调用到多智能体协同闭环的完整流程。
> 所有命令均经 2026-08-06 真实模式回归验证（耗时 30.1s 完成反馈迭代，假设 v1 → v2）。

---

## 一、系统架构概览

```
┌───────────────────────────────────────────────────────────┐
│                    前端 (Vue 3 + Vite)                     │
│   首页 / 工作台 / 演示模式 / 报告页 / 辩论页               │
└────────────────────────┬──────────────────────────────────┘
                         │ HTTP / SSE
┌────────────────────────▼───────────────────────────────────┐
│              后端 (FastAPI + LangGraph)                    │
│  ┌─────────────────────────────────────────────────────┐   │
│  │  多智能体编排图（11 个 Agent）                        │   │
│  │  parse → orchestrator → literature_mining           │   │
│  │        → data_profiling → geo_expert                │   │
│  │        → hypothesis_generator → critic              │   │
│  │        → debate → experiment_designer                │   │
│  │        → scoring → report_writer                    │   │
│  └─────────────────────────────────────────────────────┘   │
│  ┌─────────────────────────────────────────────────────┐   │
│  │  人在回路：HumanFeedbackAgent（按需触发）            │   │
│  └─────────────────────────────────────────────────────┘   │
└────────────────────────┬──────────────────────────────────┘
                         │ DashScope SDK
┌────────────────────────▼───────────────────────────────────┐
│           阿里云百炼 / DashScope Qwen API                  │
│   qwen-max（文本） / qwen-vl-max（视觉） / text-embedding-v2 │
└─────────────────────────────────────────────────────────────┘
```

### 1.1 核心组件
| 层级 | 组件 | 技术栈 | 说明 |
|---|---|---|---|
| 前端 | Vue 3 + Vite + Pinia | Vue 3, TypeScript, Element Plus | 5173 端口 |
| 后端 | FastAPI + LangGraph | Python 3.11, SQLAlchemy, SQLite | 8000 端口 |
| LLM | Qwen（百炼） | dashscope SDK | 真实模式必选 |
| RAG | FAISS + DashScope Embedding | text-embedding-v2, 1536 维 | 文献检索 |
| 存储 | SQLite + 文件系统 | `backend/data/zhice.db`, `storage/`, `exports/` | 自动初始化 |

### 1.2 多智能体清单
| # | Agent | 类型 | 职责 |
|---|---|---|---|
| 1 | `parse` | 文件解析 | 解析 PDF / CSV / Excel / 图片 / TXT / SVG |
| 2 | `orchestrator` | 总控 | 制定执行计划，分析研究问题 |
| 3 | `literature_mining` | 文献挖掘 | 从 PDF 提取关键证据，禁止虚构引用 |
| 4 | `data_profiling` | 数据分析 | 测井曲线统计、缺失值检测 |
| 5 | `geo_expert` | 地质专家 | 地质机制解释 |
| 6 | `hypothesis_generator` | 假设生成 | 生成 12 字段标准化研究计划 |
| 7 | `critic` | 批判审稿 | 审稿意见、改进建议 |
| 8 | `debate` | 辩论 | 3 方 × 3 轮：支持方/反对方/方法学审查 |
| 9 | `experiment_designer` | 实验设计 | Baselines、Metrics、验证路径 |
| 10 | `scoring` | 评分 | 创新性/可验证性/证据强度/应用潜力 |
| 11 | `report_writer` | 报告生成 | Markdown 报告，可导出 MD/PDF/JSON |
| (按需) | `human_feedback` | 人在回路 | 基于用户反馈迭代假设版本 |

---

## 二、环境准备

### 2.1 系统要求
- Windows 10/11（已验证）或 Linux / macOS
- Python 3.11+（推荐使用项目自带 `.venv`）
- Node.js 18+（前端构建）
- 阿里云百炼账号 + DashScope API Key

### 2.2 配置真实模式
编辑 `zhice-shenyuan/backend/.env`：

```ini
# ===== 阿里云百炼 / DashScope Qwen 调用 =====
DASHSCOPE_API_KEY=sk-ws-xxxxxxxxxxxxxxxxxxxxxxxxxxxxx   # 替换为真实 Key
QWEN_MODEL=qwen-max                                     # 文本对话模型
QWEN_VL_MODEL=qwen-vl-max                               # 视觉理解模型（第 3 阶段）
QWEN_EMBED_MODEL=text-embedding-v2                      # 文本向量化模型（RAG）
QWEN_TIMEOUT=60                                          # 请求超时（秒）
QWEN_MAX_RETRIES=3                                        # 重试次数

# ===== Mock 模式开关（演示前必须为 false）=====
USE_MOCK_LLM=false
```

> 关键开关：`USE_MOCK_LLM=false` 切换到真实模式。所有 LLM 调用都会通过阿里云百炼 DashScope 完成，并保留调用记录作为比赛凭证。

### 2.3 验证 Qwen API 连通性
```powershell
cd e:\CompertationsProjects\techSolution-Source\techSolution\zhice-shenyuan\backend
.venv\Scripts\python.exe ..\scripts\test_qwen_api.py
```
预期输出包含 `Qwen API 连通性验证通过`，否则检查 API Key 与网络。

---

## 三、真实模式启动流程

### 3.1 启动后端（必须使用 .venv）

```powershell
cd e:\CompertationsProjects\techSolution-Source\techSolution\zhice-shenyuan\backend
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

**验证**：
```powershell
curl.exe -s http://127.0.0.1:8000/api/health
```
预期响应（关键字段 `use_mock_llm: false`）：
```json
{"status":"ok","app":"智策深源","version":"0.1.0","env":"development","use_mock_llm":false}
```

### 3.2 启动前端

```powershell
cd e:\CompertationsProjects\techSolution-Source\techSolution\zhice-shenyuan\frontend
npm run dev
```
访问 http://localhost:5173/ ，首页应正常加载。

### 3.3 常见启动故障
| 故障 | 排查 | 解决 |
|---|---|---|
| 端口 8000 被占用 | `Get-NetTCPConnection -LocalPort 8000` | 停止占用进程 `Stop-Process -Id <PID> -Force` |
| `use_mock_llm: true` 未切换 | uvicorn 缓存了旧 .env | 重启 uvicorn；删除 `__pycache__` |
| Qwen 调用超时 | 网络问题或 Key 失效 | 检查 Key；自动回退到 Mock 模式（60s 超时保护） |
| `ModuleNotFoundError: app` | 工作目录错误 | 必须在 `backend/` 目录下启动 |

---

## 四、教学演示流程（端到端）

### 4.1 演示路径（推荐 5 分钟版）

```
首页 → 演示模式 → 一键启动 → 任务详情 → 报告页 → 辩论页 → 反馈迭代 → 导出
```

### 4.2 详细步骤

#### 步骤 1：访问首页（30 秒）
- 浏览器打开 http://localhost:5173/
- 展示：标题、核心能力四宫格、比赛亮点
- **教学要点**：强调"国产 Qwen 大模型，通过阿里云百炼调用"

#### 步骤 2：进入演示模式（30 秒）
- 点击顶部导航"演示模式"
- 或直接访问 http://localhost:5173/demo
- 展示：一键演示介绍
- **教学要点**：演示数据已预置（5 口井 + 4 篇文献 + 地震数据）

#### 步骤 3：一键启动演示（2 分钟）
- 点击"一键启动演示"按钮
- 系统自动：
  1. 创建演示项目（ID: `27f818dc99c84a0988bac763f583b3d2`）
  2. 上传 3 个文件（CSV 测井 / TXT 文献 / SVG 图件）
  3. 启动 9 个 Agent 协同执行（约 8-15 秒）
- 实时观察 Agent 推进过程
- **教学要点**：每个 Agent 卡片实时刷新状态（pending → running → success）

#### 步骤 4：查看任务详情（1 分钟）
- 任务完成后点击"查看任务"
- 或访问 http://localhost:5173/workspace/<task_id>
- 展示：
  - 任务元信息（标题、研究方向、研究问题）
  - 证据链标签（10 条证据链，7 条参考文献，所有引用均带 DOI）
  - Agent 执行时间线
- **教学要点**：参考文献禁止虚构，只从上传文献或公开 DOI 引用

#### 步骤 5：查看完整报告（1 分钟）
- 访问 http://localhost:5173/report/<task_id>
- 展示：
  - 标题：断裂-热液流体-溶蚀改造耦合控制深层碳酸盐岩优质储层发育
  - 12 字段标准化研究计划（Problem Statement / Rationale / Methods / Experiments / Results ...）
  - 7 个实施步骤
  - 参考文献列表（带可点击 DOI 链接）
- 点击右上角 `Markdown` / `PDF` / `JSON` 导出
- **教学要点**：12 字段对标学术研究计划，证据链可追溯

#### 步骤 6：Agent 三方辩论（1 分钟）
- 访问 http://localhost:5173/debate/<task_id>
- 点击"开始辩论"
- 等待 ~15 秒，展示 3 方 × 3 轮 = 9 条辩论记录：
  - 支持方：为假设辩护，提供支持论据
  - 反对方：质疑假设，提出反例与风险
  - 方法学审查：审查方法学严谨性与可证伪性
- **教学要点**：辩论机制提升假设质量，体现批判性思维

#### 步骤 7：人在回路反馈迭代（1 分钟，关键）
**API 触发方式**：
```powershell
curl.exe -X POST http://127.0.0.1:8000/api/tasks/<task_id>/feedback `
  -H "Content-Type: application/json" `
  -d '{\"feedback_type\":\"补充参考文献\",\"user_comment\":\"建议补充热液矿物包裹体证据\"}'
```
或运行验证脚本：
```powershell
cd zhice-shenyuan\backend
.venv\Scripts\python.exe ..\scripts\verify_feedback.py
```
- 观察任务状态变化（success → running → success）
- 验证假设版本递增（v1 → v2）
- **教学要点**：真实 Qwen 调用，约 30 秒完成；超时自动回退到 Mock

#### 步骤 8：导出比赛凭证（1 分钟）
- 报告页点击"Markdown"/"PDF"/"JSON"导出
- 文件保存到 `backend/exports/`
- 查看调用凭证：
```powershell
curl.exe -s http://127.0.0.1:8000/api/qwen/calls | Out-File -FilePath qwen_calls.json -Encoding utf8
```
- **教学要点**：保留所有 Qwen 调用记录作为比赛凭证（timestamp、model、token、latency）

### 4.3 完整端到端自动化验证（备用）

若现场需快速自检，运行端到端脚本：
```powershell
cd zhice-shenyuan\backend
.venv\Scripts\python.exe ..\scripts\verify_real_e2e.py
```
脚本流程：
1. 上传 3 个文件（CSV / TXT / SVG）
2. 创建任务
3. 轮询任务状态（超时 300s）
4. 验证假设质量（12 字段、7 参考文献）
5. 验证导出（MD / PDF / JSON 三种格式）

预期输出：
```
[task done] status=success elapsed=219s
[agents] 9 个，全部成功
[hypothesis] 12 字段完整
[references] 7 条
[exports] MD/PDF/JSON 全部导出
[OK] 真实模式端到端验证通过
```

---

## 五、关键 API 端点速查

### 5.1 任务管理
| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 健康检查（含 `use_mock_llm`） |
| GET | `/api/projects` | 项目列表 |
| POST | `/api/projects` | 创建项目 |
| POST | `/api/tasks` | 创建任务（启动多智能体） |
| GET | `/api/tasks/{id}` | 查询任务状态 |
| POST | `/api/tasks/{id}/cancel` | 取消任务 |
| GET | `/api/tasks/{id}/agents` | Agent 执行记录 |
| GET | `/api/tasks/{id}/hypotheses` | 假设列表 |
| GET | `/api/tasks/{id}/evidence` | 证据链 |
| GET | `/api/tasks/{id}/feedbacks` | 反馈历史 |

### 5.2 文件与导出
| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/files/upload` | 上传文件（multipart） |
| GET | `/api/files` | 文件列表 |
| GET | `/api/tasks/{id}/export?format=md\|pdf\|json` | 导出报告 |

### 5.3 反馈与 Qwen 凭证
| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/tasks/{id}/feedback` | 提交反馈（触发人在回路） |
| GET | `/api/qwen/calls` | Qwen 调用记录（比赛凭证） |

### 5.4 反馈类型枚举
```python
FeedbackType.MORE_GEOLOGICAL      # 更偏地质机制
FeedbackType.MORE_ENGINEERING     # 更偏工程验证
FeedbackType.INCREASE_NOVELTY     # 提高创新性
FeedbackType.ADD_REFERENCES       # 补充参考文献
FeedbackType.REDESIGN_EXPERIMENT  # 重新设计实验
```

---

## 六、验证脚本集

所有脚本位于 `zhice-shenyuan/scripts/`，使用 `backend/.venv` 运行：

| 脚本 | 用途 | 期望耗时 |
|---|---|---|
| `test_qwen_api.py` | Qwen API 连通性自检 | < 5s |
| `verify_d2.py` | D.2 文件上传流程测试 | < 30s |
| `verify_e1.py` | E.1 稳定性测试（3 次连续） | < 30s |
| `verify_real_e2e.py` | 真实模式端到端 | ~220s |
| `verify_rag_feedback.py` | RAG 向量 + 反馈迭代 | ~60s |
| `verify_feedback.py` | 单独验证反馈迭代 | ~30s |
| `check_task.py` | 检查任务详情与 Agent 进度 | < 5s |

典型用法：
```powershell
cd zhice-shenyuan\backend
.venv\Scripts\python.exe ..\scripts\check_task.py <task_id>
```

---

## 七、故障排查指南

### 7.1 任务卡在 `running` 状态
**症状**：任务超过 5 分钟未完成，Agent 状态为 `running`。
**原因**：Qwen API 调用阻塞（网络/Key 失效）。
**解决**：
1. 取消任务：`curl.exe -X POST http://127.0.0.1:8000/api/tasks/<id>/cancel`
2. 检查后端日志中是否有 `Qwen 调用超时` 警告
3. 确认 `.env` 中 `DASHSCOPE_API_KEY` 有效
4. 重启后端：终止 uvicorn 进程后重新启动

### 7.2 Qwen 调用超时回退
**症状**：日志出现 `Qwen 调用超时（60s），回退到 Mock 模式`。
**说明**：这是预期的容错行为，任务仍会完成，但输出可能为预置 Mock 数据。
**处理**：
- 比赛现场可接受（保证演示不中断）
- 事后检查网络/Key，重新运行任务以获取真实输出

### 7.3 端口冲突
```powershell
# 查看 8000 端口占用
Get-NetTCPConnection -LocalPort 8000
# 终止占用进程
Stop-Process -Id <PID> -Force
```

### 7.4 前端页面空白
**症状**：访问页面显示空白。
**原因**：`DefaultLayout.vue` 使用了 `<RouterView />` 而非 `<slot />`。
**验证**：已修复，确保 `frontend/src/layouts/DefaultLayout.vue` 使用 `<slot />`。

### 7.5 SQLite 数据库锁
**症状**：`database is locked` 错误。
**解决**：删除 `backend/data/zhice.db-journal`，重启后端。

---

## 八、比赛凭证存档

### 8.1 必备凭证清单
1. **Qwen API 调用记录**：`/api/qwen/calls` 返回 JSON
2. **任务执行截图**：任务详情页 / 报告页 / 辩论页
3. **导出报告**：MD / PDF / JSON 三种格式
4. **假设版本递增证明**：`/api/tasks/{id}/hypotheses` 显示 v1, v2 同时存在
5. **辩论记录**：`/api/tasks/{id}/debate` 含 9 条辩论记录
6. **健康检查响应**：`/api/health` 显示 `use_mock_llm: false`

### 8.2 截图目录
所有截图保存至 `zhice-shenyuan/docs/screenshots/`：
- `01_home.png` - 首页
- `02_workspace.png` - 工作台
- `03_task_detail.png` - 任务详情（含证据链）
- `04_report.png` - 研究报告
- `05_debate.png` - Agent 三方辩论
- `06_demo.png` - 演示模式
- `07_qwen_calls.png` - Qwen 调用凭证

### 8.3 自动化凭证导出
```powershell
# 导出所有 Qwen 调用记录
curl.exe -s http://127.0.0.1:8000/api/qwen/calls `
  --output zhice-shenyuan/docs/screenshots/qwen_calls.json

# 导出任务假设
curl.exe -s http://127.0.0.1:8000/api/tasks/<task_id>/hypotheses `
  --output zhice-shenyuan/docs/screenshots/hypotheses.json
```

---

## 九、演示流程检查清单（Pre-Demo Checklist）

演示前 30 分钟完成以下检查：

- [ ] `.env` 中 `DASHSCOPE_API_KEY` 已替换为有效 Key
- [ ] `.env` 中 `USE_MOCK_LLM=false`
- [ ] 后端启动，`/api/health` 返回 `use_mock_llm: false`
- [ ] 前端启动，http://localhost:5173/ 可访问
- [ ] 演示项目存在（`/api/projects` 返回非空）
- [ ] 至少 1 个成功任务可演示（`/api/tasks?status=success`）
- [ ] 报告导出功能正常（MD/PDF/JSON）
- [ ] 反馈迭代功能正常（`verify_feedback.py` 通过）
- [ ] 截图目录已创建：`docs/screenshots/`
- [ ] 网络连通阿里云百炼（`test_qwen_api.py` 通过）

---

## 十、附录：典型数据规格

### 10.1 演示任务规格
| 项 | 值 |
|---|---|
| 任务 ID（示例） | `1eab4602306e47edb0f5fbc38619b30b` |
| 项目 ID | `27f818dc99c84a0988bac763f583b3d2` |
| 任务标题 | 【演示】深层碳酸盐岩储层甜点区预测 |
| 研究方向 | 油气勘探预测 |
| 研究问题 | 某盆地深层碳酸盐岩储层发育的主控因素是什么？如何基于断裂-热液-溶蚀耦合机制预测甜点区？ |
| 假设标题 | 断裂-热液流体-溶蚀改造耦合控制深层碳酸盐岩优质储层发育 |
| 假设字段数 | 12 |
| 参考文献数 | 7 |
| 证据链数 | 10 |
| Agent 数 | 9（主流程） + 1（人在回路，按需） |
| 辩论轮次 | 3 方 × 3 轮 = 9 条 |
| 综合评分 | 78.6 |

### 10.2 Qwen 模型规格
| 模型 | 用途 | 维度/Token | 单次延迟（典型） |
|---|---|---|---|
| `qwen-max` | 文本对话 / 假设生成 | 4096 tokens | 5-30s |
| `qwen-vl-max` | 视觉理解（地震剖面） | - | 10-40s |
| `text-embedding-v2` | RAG 向量化 | 1536 维 | < 1s |

### 10.3 关键文件路径
```
zhice-shenyuan/
├── backend/
│   ├── .env                              # 环境变量（含 API Key）
│   ├── app/
│   │   ├── services/qwen_client.py      # Qwen 客户端（含超时保护）
│   │   ├── agents/
│   │   │   ├── graph.py                 # 多智能体编排
│   │   │   ├── human_feedback.py        # 人在回路 Agent
│   │   │   └── ...
│   │   ├── rag/embedder.py               # RAG 向量化
│   │   └── api/
│   │       ├── tasks.py                  # 任务 API
│   │       └── feedback.py              # 反馈 API
│   ├── data/zhice.db                     # SQLite 数据库
│   ├── storage/                          # 上传文件
│   └── exports/                          # 导出报告
├── frontend/
│   ├── src/
│   │   ├── router/index.ts               # 路由（5 个核心页面）
│   │   ├── layouts/DefaultLayout.vue     # 布局（使用 <slot />）
│   │   └── views/
│   │       ├── HomeView.vue              # 首页
│   │       ├── WorkspaceView.vue         # 工作台
│   │       ├── ReportView.vue            # 报告页
│   │       ├── DebateView.vue            # 辩论页
│   │       └── DemoView.vue              # 演示模式
│   └── ...
├── scripts/
│   ├── test_qwen_api.py                  # Qwen API 自检
│   ├── verify_real_e2e.py                # 端到端验证
│   ├── verify_feedback.py                # 反馈迭代验证
│   ├── verify_rag_feedback.py            # RAG + 反馈验证
│   ├── verify_d2.py                      # D.2 文件上传测试
│   ├── verify_e1.py                      # E.1 稳定性测试
│   └── check_task.py                     # 任务状态检查
└── docs/
    ├── real_mode_runbook.md              # 本文档
    ├── demo_script.md                    # 演示脚本
    ├── ppt_outline.md                    # PPT 大纲
    └── screenshots/                      # 截图存档
```

---

**文档版本**：v1.0
**最后验证日期**：2026-08-06
**验证者**：智策深源项目组
**真实模式回归结果**：✅ 全流程通过（端到端 219s / 反馈迭代 30.1s / 假设 v1→v2 / 9 条辩论记录）
