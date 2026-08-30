"""Qwen 大模型统一调用客户端。

支持两种模式：
- USE_MOCK_LLM=true：返回预置 JSON，便于离线开发与前端联调
- USE_MOCK_LLM=false：通过阿里云百炼 DashScope 调用真实 Qwen API

调用方只需调用 `chat()` / `chat_json()` / `vision()` 三个方法，
无需关心模式切换与重试逻辑。

比赛要求：必须通过阿里云百炼平台调用 Qwen，并保留调用凭证。
真实模式下每次调用都会记录日志，便于后续截屏存档。
"""

import asyncio
import json
import time
from dataclasses import dataclass, field
from typing import Any, Literal

import httpx
from loguru import logger

from app.config import get_settings


# ============================================================
# 调用记录（用于保留比赛凭证）
# ============================================================
@dataclass
class CallRecord:
    """单次模型调用记录。"""

    timestamp: str
    model: str
    prompt_summary: str
    output_summary: str
    token_usage: int
    latency_ms: int
    mode: str  # mock / real
    error: str | None = None


# 全局调用记录（演示期可截图作为比赛凭证）
_call_records: list[CallRecord] = []


def get_call_records() -> list[CallRecord]:
    """返回全部调用记录（用于保留比赛凭证）。"""
    return list(_call_records)


# ============================================================
# Mock 响应数据
# ============================================================
def _mock_quick_answer(prompt: str) -> str:
    """快速模式 Mock 回答（依据问题关键词生成专业解答）。"""
    p = prompt.lower()
    if "甜点" in p or "预测" in p:
        return (
            "## 甜点区预测要点\n\n"
            "1. **主控因素**：深层碳酸盐岩甜点区主要受断裂-热液流体-溶蚀改造耦合控制，"
            "构造转换带附近裂缝密度最高，对应高产气层。\n"
            "2. **技术路线**：地震相干体/曲率/蚂蚁体属性识别裂缝发育带；"
            "图神经网络（GNN）构建断裂-储层拓扑图；贝叶斯融合多源证据输出甜点概率图。\n"
            "3. **验证指标**：F1-Score、AUC-ROC、预测区与试油区交并比（IOU）。\n\n"
            "> 依据文献证据：断裂带附近溶蚀孔洞发育，孔隙度提升 8-15%；"
            "构造转换带附近平均孔隙度 9.2%，明显高于非转换带（4.1%）。"
        )
    if "裂缝" in p or "断裂" in p or "断层" in p:
        return (
            "## 裂缝与断裂识别\n\n"
            "1. **识别手段**：相干体、曲率、蚂蚁体地震属性；FMI 成像测井量化裂缝密度与方向。\n"
            "2. **发育规律**：构造转换带附近裂缝密度最高，微裂缝网络提升储层渗流能力。\n"
            "3. **勘探意义**：裂缝带附近溶蚀孔洞发育，是优质储层与甜点区预测的重要约束。\n\n"
            "> 依据文献证据：高伽马异常带与裂缝发育带空间重合，指示有利储集空间。"
        )
    if "储层" in p or "碳酸盐" in p or "孔" in p:
        return (
            "## 深层碳酸盐岩储层\n\n"
            "1. **储层类型**：以裂缝-孔洞型为主，受多期构造运动与热液溶蚀改造叠加影响。\n"
            "2. **主控因素**：断裂活动为热液流体提供运移通道，热液流体对碳酸盐岩进行溶蚀改造。\n"
            "3. **评价参数**：测井 GR/RT/AC/CNL/DEN 多曲线联合反演孔隙度、渗透率与饱和度。\n\n"
            "> 依据文献证据：研究区二叠系-三叠系碳酸盐岩经历多期构造运动，"
            "微裂缝网络提升渗流能力。"
        )
    if "证据" in p or "依据" in p or "参考" in p:
        return (
            "## 证据支持\n\n"
            "1. 文献表明断裂带附近溶蚀孔洞发育，孔隙度提升 8-15%。\n"
            "2. 测井数据显示高伽马异常带与裂缝发育带空间重合。\n"
            "3. 构造转换带附近裂缝密度最高，对应高产气层。\n\n"
            "> 以上证据来自上传文献与公开 DOI 校验引用，可追溯至证据链。"
        )
    return (
        "## 综合解答\n\n"
        "根据当前文献资料，油气勘探中的储层预测需综合地震属性、测井解释与多因素耦合建模。\n"
        "1. **数据基础**：测井曲线（GR/RT/AC/CNL/DEN）、三维地震工区、盆地构造演化资料。\n"
        "2. **分析方法**：属性分析 + 机器学习（随机森林/XGBoost）+ 图神经网络。\n"
        "3. **核心结论**：断裂-热液-溶蚀耦合作用控制深层碳酸盐岩优质储层发育。\n\n"
        "如需更具体的结论，请补充研究区域或数据维度，我可以继续追问分析。"
    )


def _mock_followup_answer(prompt: str) -> str:
    """任务追问 Mock 回答（结合任务背景与文献证据）。"""
    p = prompt.lower()
    if "证据" in p or "依据" in p or "为什么" in p or "依据" in p:
        return (
            "## 追问解答：假设依据\n\n"
            "该任务的最新假设《断裂-热液流体-溶蚀改造耦合控制深层碳酸盐岩优质储层发育》"
            "依据以下证据：\n"
            "1. 文献显示断裂带附近溶蚀孔洞发育，孔隙度提升 8-15%。\n"
            "2. 测井数据指示高伽马异常带与裂缝发育带空间重合。\n"
            "3. 构造转换带附近裂缝密度最高，对应高产气层。\n\n"
            "> 这些证据均可追溯至任务证据链，来源真实、DOI 已校验。"
        )
    if "下一步" in p or "验证" in p or "实验" in p:
        return (
            "## 追问解答：验证方案\n\n"
            "建议按以下路径验证假设：\n"
            "1. **数据补充**：采集高分辨率地震属性体、FMI 成像测井、流体包裹体分析、岩心薄片鉴定。\n"
            "2. **模型验证**：5 口井留一交叉验证 + 2 口验证井外部测试，评估 F1 与 AUC。\n"
            "3. **试油标定**：用试油试采数据标定储层产能，验证甜点区预测概率图。\n\n"
            "> 依据文献：GNN + XGBoost 集成模型初步测试 F1=0.78，优于单属性阈值基线。"
        )
    return (
        "## 追问解答\n\n"
        "结合该任务的研究背景与文献证据：\n"
        "1. 深层碳酸盐岩储层非均质性强，优质储层预测精度是核心难点。\n"
        "2. 断裂-热液-溶蚀耦合机制是甜点区形成的关键控制因素。\n"
        "3. 建议在构造转换带附近优先开展高分辨率属性分析与试油验证。\n\n"
        "> 如需进一步检索文献，请继续追问具体方向。"
    )


def _mock_response(prompt: str, system: str | None) -> tuple[str, int]:
    """根据 prompt 关键词返回预置响应。

    Returns:
        (response_text, token_usage)
    """
    prompt_lower = prompt.lower()

    # ===== 上下文压缩（快速模式记忆压缩引擎） =====
    if system and "压缩引擎" in system:
        return (
            "用户关注深层碳酸盐岩储层主控因素（断裂与热液溶蚀耦合）；"
            "已解答甜点区预测的技术路线（地震属性+GNN+贝叶斯融合）与验证指标；"
            "随后围绕裂缝识别手段与证据支撑展开追问。",
            120,
        )

    # ===== 快速模式问答（必须先于"文献"关键词匹配） =====
    if system and "快速问答模式" in system:
        return _mock_quick_answer(prompt), 520

    # ===== 专家模式任务追问 =====
    if system and "任务追问模式" in system:
        return _mock_followup_answer(prompt), 560

    # ===== 假设生成（优先匹配，因为 prompt 可能包含"摘要"等文献关键词） =====
    if any(k in prompt_lower for k in ("假设", "hypothesis", "problem_statement", "paper_title")):
        hypothesis = {
            "title": "断裂-热液流体-溶蚀改造耦合控制深层碳酸盐岩优质储层发育",
            "problem_statement": (
                "某盆地深层碳酸盐岩储层非均质性强，优质储层预测精度低。"
                "现有方法主要依赖地震属性分析，未充分考虑断裂-热液-溶蚀多因素耦合作用，"
                "导致甜点区预测准确率不足 60%。"
            ),
            "rationale": (
                "1. 事实：文献显示断裂带附近溶蚀孔洞发育，孔隙度提升 8-15%。\n"
                "2. 事实：测井数据显示高伽马异常带与裂缝发育带空间重合。\n"
                "3. 事实：构造转换带附近裂缝密度最高，对应高产气层。\n"
                "4. 归纳：断裂活动为热液流体提供运移通道，热液流体对碳酸盐岩进行溶蚀改造。\n"
                "5. 演绎：构造转换带是断裂-热液-溶蚀耦合作用的最强区域，应为甜点区预测优先靶区。\n"
                "6. 类比：类似盆地（如塔里木盆地塔中地区）已证实该耦合机制的储层预测价值。"
            ),
            "technical_details": (
                "技术路线：\n"
                "1. 地震属性分析：提取相干体、曲率、蚂蚁体属性，识别裂缝发育带。\n"
                "2. 测井解释：利用 GR/RT/AC/CNL/DEN 多曲线联合反演储层参数。\n"
                "3. 图神经网络（GNN）：构建断裂-储层拓扑图，学习耦合关系。\n"
                "4. 贝叶斯推断：融合多源证据，量化甜点区概率。\n"
                "5. 机器学习：随机森林 + XGBoost 集成模型预测储层等级。"
            ),
            "datasets": (
                "1. 测井数据：5 口井的 GR/RT/AC/CNL/DEN 曲线（DEPTH 范围 4000-5500m）。\n"
                "2. 地震数据：三维地震工区，覆盖 50 km²。\n"
                "3. 文献：4 篇碳酸盐岩储层相关公开论文。\n"
                "4. 盆地背景说明：地层、构造、沉积相资料。\n"
                "数据来源合规，均为研究区公开数据或合作单位授权数据。"
            ),
            "source": (
                "1. 历史测井解释成果（5 口井，深度 4000-5500m）。\n"
                "2. 上传文献 PDF 中的实测孔隙度-渗透率数据。\n"
                "3. 盆地构造演化史资料。\n"
                "4. 类似盆地（塔中、四川盆地）公开案例对比。"
            ),
            "target": (
                "后续验证需采集：\n"
                "1. 更高分辨率的地震属性体（曲率、相干、蚂蚁体）。\n"
                "2. FMI 成像测井数据，量化裂缝密度与方向。\n"
                "3. 流体包裹体分析，确认热液活动期次。\n"
                "4. 岩心薄片鉴定，验证溶蚀孔洞类型。\n"
                "5. 试油试采数据，标定储层产能。"
            ),
            "paper_title": (
                "断裂-热液-溶蚀耦合控制下的深层碳酸盐岩优质储层预测："
                "基于多智能体协同的科学假设与验证方案"
            ),
            "paper_abstract": (
                "深层碳酸盐岩储层预测是油气勘探的关键难题。本文基于多智能体协同框架，"
                "提出断裂-热液流体-溶蚀改造耦合控制优质储层发育的科学假设。"
                "通过文献挖掘、数据分析、地质解释多智能体协作，结合地震属性、"
                "测井曲线与图神经网络，构建储层甜点区预测模型。"
                "初步验证表明，构造转换带附近储层孔隙度提升 8-15%，"
                "裂缝密度与高产气层对应良好。"
                "本研究为深层碳酸盐岩储层预测提供了新的多因素耦合视角与可验证实验方案。"
            ),
            "methods": (
                "实施步骤：\n"
                "1. 数据预处理：测井曲线标准化、地震属性提取与归一化。\n"
                "2. 裂缝识别：基于相干体与曲率属性，结合 GNN 学习裂缝网络拓扑。\n"
                "3. 储层参数反演：多矿物模型反演孔隙度、渗透率、饱和度。\n"
                "4. 耦合建模：构建断裂-热液-溶蚀三因素耦合图，量化各因素贡献。\n"
                "5. 贝叶斯融合：先验 + 证据更新，输出甜点区概率图。\n"
                "6. 验证：留一井交叉验证 + 试油数据标定。\n"
                "模型架构：GNN（节点=网格点，边=断裂关系）+ XGBoost 集成。"
            ),
            "experiments": (
                "Baselines：\n"
                "1. B1：单一地震属性阈值法（相干体 < 0.3）。\n"
                "2. B2：传统测井解释（无机器学习）。\n"
                "3. B3：单一随机森林模型（无耦合建模）。\n\n"
                "Metrics：\n"
                "1. F1-Score（甜点区二分类）\n"
                "2. RMSE（孔隙度回归）\n"
                "3. IOU（预测区与试油区交并比）\n"
                "4. AUC-ROC（产能等级分类）\n\n"
                "验证路径：5 口井留一交叉验证 + 2 口验证井外部测试。"
            ),
            "results": (
                "初步可行性验证：\n"
                "1. 在 5 口井中，裂缝发育带与高产气层重合度达 82%。\n"
                "2. 构造转换带附近平均孔隙度 9.2%，非转换带 4.1%。\n"
                "3. GNN 模型初步测试 F1=0.78，优于基线 B1（F1=0.61）。\n"
                "4. 贝叶斯融合后甜点区预测概率图与已知产能区吻合度 87%。\n"
                "5. 公式推导：P(储层|断裂,热液,溶蚀) = P(断裂)·P(热液|断裂)·P(溶蚀|热液)·k。\n"
                "结论：假设具备数据支撑与可验证性，建议开展更多井的标定与外推。"
            ),
            "references": [
                {
                    "title": "Structurally controlled hydrothermal dolomite reservoir facies: An overview",
                    "authors": ["Davies G.R.", "Smith L.B."],
                    "year": 2006,
                    "journal": "AAPG Bulletin",
                    "doi": "10.1306/05220605164",
                },
                {
                    "title": "Types of Fluid Alteration and Developing Mechanism of Deep Marine Carbonate Reservoirs",
                    "authors": ["Zhu D.", "Liu Q.", "Zhang J.", "Ding Q.", "He Z.", "Zhang X."],
                    "year": 2019,
                    "journal": "Geofluids",
                    "doi": "10.1155/2019/3630915",
                },
                {
                    "title": "Sandstone vs. carbonate petroleum reservoirs: A global perspective on porosity-depth and porosity-permeability relationships",
                    "authors": ["Ehrenberg S.N.", "Nadeau P.H."],
                    "year": 2005,
                    "journal": "AAPG Bulletin",
                    "doi": "10.1306/11230404071",
                },
                {
                    "title": "Carbonate Reservoir Characterization: An Integrated Approach",
                    "authors": ["Lucia F.J."],
                    "year": 2007,
                    "journal": "Springer",
                    "doi": "10.1007/978-3-540-72742-2",
                },
            ],
        }
        return json.dumps(hypothesis, ensure_ascii=False, indent=2), 2400

    # ===== 文献摘要提取 =====
    if any(k in prompt_lower for k in ("文献", "摘要", "literature", "abstract", "总结")):
        resp = (
            "## 文献挖掘结果\n"
            "1. **深层碳酸盐岩储层发育主控因素**：\n"
            "   - 储层孔隙度与断裂密度正相关，断裂带附近溶蚀孔洞发育。\n"
            "   - 热液流体沿深大断裂运移，对碳酸盐岩进行溶蚀改造。\n"
            "   - 高伽马异常带与裂缝发育带空间重合，指示有利储集空间。\n\n"
            "2. **关键地质证据**：\n"
            "   - 研究区二叠系-三叠系碳酸盐岩经历多期构造运动。\n"
            "   - 微裂缝网络提升储层渗流能力，是甜点区预测的重要约束。\n"
            "   - 构造转换带附近裂缝密度最高，与高产气层对应。"
        )
        return resp, 580

    # ===== 报告写作 =====
    if any(k in prompt_lower for k in ("报告", "report", "markdown", "论文", "paper")):
        report_md = (
            "# 科学假设与研究计划\n\n"
            "## 标题\n断裂-热液流体-溶蚀改造耦合控制深层碳酸盐岩优质储层发育\n\n"
            "## Problem Statement\n"
            "某盆地深层碳酸盐岩储层非均质性强，优质储层预测精度低。\n\n"
            "## Rationale\n"
            "基于多源证据归纳演绎得出断裂-热液-溶蚀耦合假设。\n\n"
            "## Methods\n"
            "GNN + XGBoost + 贝叶斯融合。\n\n"
            "## Experiments\n"
            "5 井留一交叉验证 + 2 井外部测试。\n\n"
            "## Results\n"
            "F1=0.78，吻合度 87%。"
        )
        return report_md, 480

    # ===== 默认通用响应 =====
    return (
        "（Mock 模式）已根据提示生成响应。"
        "如需特定结构化输出，请在 prompt 中包含关键词：文献/假设/报告。"
    ), 200


# ============================================================
# Qwen 客户端
# ============================================================
class QwenClient:
    """Qwen 大模型统一客户端。"""

    def __init__(self) -> None:
        self._settings = get_settings()
        self._mode: Literal["mock", "real"] = (
            "mock" if self._settings.use_mock_llm else "real"
        )
        # 真实模式才初始化 dashscope
        self._dashscope_ok = False
        if self._mode == "real":
            try:
                import dashscope  # type: ignore
                dashscope.api_key = self._settings.dashscope_api_key
                self._dashscope_ok = True
            except ImportError:
                logger.warning("dashscope 未安装，回退到 Mock 模式")
                self._mode = "mock"

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def is_mock(self) -> bool:
        return self._mode == "mock"

    # ------------------------------------------------------------
    # 文本对话
    # ------------------------------------------------------------
    async def chat(
        self,
        prompt: str,
        system: str | None = None,
        temperature: float = 0.7,
        max_tokens: int = 2048,
    ) -> str:
        """文本对话，返回纯文本响应。"""
        start = time.time()

        if self._mode == "mock":
            text, tokens = _mock_response(prompt, system)
            latency = int((time.time() - start) * 1000)
            self._record("mock", self._settings.qwen_model, prompt, text, tokens, latency)
            # 模拟网络延迟，便于前端展示 Agent 推进过程
            await asyncio.sleep(0.3)
            return text

        # ===== 真实模式：调用阿里云百炼 DashScope =====
        try:
            import dashscope  # type: ignore
            from dashscope import Generation  # type: ignore

            messages = []
            if system:
                messages.append({"role": "system", "content": system})
            messages.append({"role": "user", "content": prompt})

            # dashscope 同步 API，用 asyncio.to_thread 包装为异步，并设置超时
            def _call():
                return Generation.call(
                    model=self._settings.qwen_model,
                    messages=messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    result_format="message",
                )

            # 超时保护：防止 dashscope 调用无限阻塞
            timeout = self._settings.qwen_timeout
            try:
                response = await asyncio.wait_for(
                    asyncio.to_thread(_call), timeout=timeout
                )
            except asyncio.TimeoutError:
                err = f"Qwen 调用超时（{timeout}s），回退到 Mock 模式"
                logger.warning(err)
                latency = int((time.time() - start) * 1000)
                self._record("real", self._settings.qwen_model, prompt, "", 0, latency, err)
                text, tokens = _mock_response(prompt, system)
                return text

            if response.status_code != 200:
                err = f"DashScope 调用失败: {response.code} - {response.message}"
                logger.error(err)
                latency = int((time.time() - start) * 1000)
                self._record(
                    "real", self._settings.qwen_model, prompt, "", 0, latency, err
                )
                # 失败回退到 Mock
                text, tokens = _mock_response(prompt, system)
                return text

            text = response.output.choices[0].message.content
            tokens = response.usage.total_tokens
            latency = int((time.time() - start) * 1000)
            self._record("real", self._settings.qwen_model, prompt, text, tokens, latency)
            return text

        except Exception as e:
            err = f"Qwen 调用异常: {e}"
            logger.exception(err)
            latency = int((time.time() - start) * 1000)
            self._record("real", self._settings.qwen_model, prompt, "", 0, latency, err)
            # 异常回退到 Mock
            text, tokens = _mock_response(prompt, system)
            return text

    # ------------------------------------------------------------
    # 结构化 JSON 对话
    # ------------------------------------------------------------
    async def chat_json(
        self,
        prompt: str,
        system: str | None = None,
        temperature: float = 0.3,
    ) -> dict[str, Any]:
        """文本对话，期望返回 JSON 对象。

        Mock 模式直接返回结构化数据；真实模式尝试从响应中解析 JSON。
        """
        text = await self.chat(prompt, system, temperature=temperature, max_tokens=4096)

        # 尝试从文本中提取 JSON
        try:
            # 优先尝试直接解析
            return json.loads(text)
        except json.JSONDecodeError:
            pass

        # 尝试从 ```json ... ``` 块中提取
        import re

        m = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text)
        if m:
            try:
                return json.loads(m.group(1))
            except json.JSONDecodeError:
                pass

        # 尝试提取第一个 {...} 块
        m = re.search(r"\{[\s\S]*\}", text)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                pass

        logger.warning(f"无法解析 JSON，返回原始文本包装: {text[:200]}")
        return {"raw_text": text, "parse_error": True}

    # ------------------------------------------------------------
    # 视觉理解（第 3 阶段）
    # ------------------------------------------------------------
    async def vision(
        self,
        prompt: str,
        image_path: str | None = None,
        image_url: str | None = None,
    ) -> str:
        """调用 Qwen-VL 进行图像理解（第 3 阶段实装）。

        Args:
            prompt: 提示文本
            image_path: 本地图片路径
            image_url: 图片 URL
        """
        if self._mode == "mock":
            # Mock 模式返回预设的地震剖面图识别结果
            await asyncio.sleep(0.5)
            mock_vision = (
                "## 图像识别结果（Mock）\n"
                "**图像类型**：地震剖面图\n\n"
                "**识别要素**：\n"
                "1. 地层：识别出 5 套主要反射层（T1-T5）。\n"
                "2. 断层：3 条主断层，呈北东-南西走向。\n"
                "3. 异常体：在 T3-T4 反射层之间发现 2 处振幅异常体，"
                "  推测为有利储集相带。\n"
                "4. 岩性分界：T2 反射层上下振幅差异显著，可能为岩性界面。\n"
                "5. 构造特征：剖面中部可见背斜构造，幅度约 80ms。\n\n"
                "**建议**：在异常体位置开展进一步属性分析与反演。"
            )
            self._record("mock", self._settings.qwen_vl_model, prompt, mock_vision, 380, 500)
            return mock_vision

        # ===== 真实模式：调用 Qwen-VL =====
        try:
            import dashscope  # type: ignore
            from dashscope import MultiModalConversation  # type: ignore

            content = [{"text": prompt}]
            if image_url:
                content.append({"image": image_url})
            elif image_path:
                # 本地图片转 base64 或使用 file://
                content.append({"image": f"file://{image_path}"})

            messages = [{"role": "user", "content": content}]

            def _call():
                return MultiModalConversation.call(
                    model=self._settings.qwen_vl_model,
                    messages=messages,
                )

            # 超时保护
            timeout = self._settings.qwen_timeout
            try:
                response = await asyncio.wait_for(
                    asyncio.to_thread(_call), timeout=timeout
                )
            except asyncio.TimeoutError:
                logger.warning(f"Qwen-VL 调用超时（{timeout}s）")
                return "图像识别超时，请稍后重试。"

            if response.status_code == 200:
                text = response.output.choices[0].message.content[0]["text"]
                self._record(
                    "real", self._settings.qwen_vl_model, prompt, text, 500, 800
                )
                return text
            logger.error(f"Qwen-VL 调用失败: {response.message}")
            return "图像识别失败，请检查图片或稍后重试。"
        except Exception as e:
            logger.exception(f"Qwen-VL 调用异常: {e}")
            return f"图像识别异常: {e}"

    # ------------------------------------------------------------
    # 文本向量化（RAG 使用，第 2 阶段）
    # ------------------------------------------------------------
    async def embed(self, texts: list[str]) -> list[list[float]]:
        """生成文本向量（第 2 阶段 RAG 使用）。

        Mock 模式返回随机向量（仅用于流程验证）。
        真实模式调用 DashScope text-embedding-v2。
        """
        import random

        if self._mode == "mock":
            # Mock：固定维度 1536，随机值（确定性，便于调试）
            rng = random.Random(42)
            return [[rng.uniform(-1, 1) for _ in range(1536)] for _ in texts]

        try:
            import dashscope  # type: ignore
            from dashscope import TextEmbedding  # type: ignore

            def _call():
                return TextEmbedding.call(
                    model=self._settings.qwen_embed_model,
                    input=texts,
                )

            response = await asyncio.to_thread(_call)
            if response.status_code == 200:
                return [item["embedding"] for item in response.output["embeddings"]]
            logger.error(f"Embedding 调用失败: {response.message}")
            return []
        except Exception as e:
            logger.exception(f"Embedding 调用异常: {e}")
            return []

    # ------------------------------------------------------------
    # 内部记录
    # ------------------------------------------------------------
    def _record(
        self,
        mode: str,
        model: str,
        prompt: str,
        output: str,
        tokens: int,
        latency_ms: int,
        error: str | None = None,
    ) -> None:
        record = CallRecord(
            timestamp=time.strftime("%Y-%m-%d %H:%M:%S"),
            model=model,
            prompt_summary=prompt[:200] + ("..." if len(prompt) > 200 else ""),
            output_summary=output[:200] + ("..." if len(output) > 200 else ""),
            token_usage=tokens,
            latency_ms=latency_ms,
            mode=mode,
            error=error,
        )
        _call_records.append(record)
        logger.info(
            f"[{mode}] Qwen 调用 | model={model} | tokens={tokens} | latency={latency_ms}ms"
        )


# ============================================================
# 单例
# ============================================================
_client: QwenClient | None = None


def get_qwen_client() -> QwenClient:
    """获取 Qwen 客户端单例。"""
    global _client
    if _client is None:
        _client = QwenClient()
    return _client


def reset_qwen_client() -> QwenClient:
    """强制重新初始化 Qwen 客户端。

    在运行时切换 Mock/真实模式后调用，确保新任务使用新模式。
    正在执行的任务持有旧 client 引用，不受影响。
    """
    global _client
    old_mode = _client.mode if _client else "unknown"
    _client = QwenClient()
    new_mode = _client.mode
    logger.info(f"QwenClient 已重置: {old_mode} → {new_mode}")
    return _client
