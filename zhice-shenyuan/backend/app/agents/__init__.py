"""多智能体层。

包含核心 Agent：
- LiteratureMiningAgent：文献挖掘
- HypothesisGeneratorAgent：假设生成
- ReportWriterAgent：报告生成

第 2 阶段补充：
- DataProfilingAgent：数据分析
- GeoExpertAgent：地质专家
- OrchestratorAgent：总控

第 3 阶段补充：
- CriticAgent：批判审稿
- ExperimentDesignerAgent：实验设计
- DebateAgent：辩论编排
- HumanFeedbackAgent：人在回路反馈
"""

from app.agents.base import BaseAgent, AgentContext, AgentResult
from app.agents.literature_mining import LiteratureMiningAgent
from app.agents.hypothesis_generator import HypothesisGeneratorAgent
from app.agents.report_writer import ReportWriterAgent
from app.agents.data_profiling import DataProfilingAgent
from app.agents.geo_expert import GeoExpertAgent
from app.agents.orchestrator import OrchestratorAgent
from app.agents.human_feedback import HumanFeedbackAgent
from app.agents.critic import CriticAgent
from app.agents.experiment_designer import ExperimentDesignerAgent
from app.agents.debate import DebateAgent

# LangGraph 编排（可选依赖，不可用时回退手动编排）
try:
    from app.agents.graph import build_graph, run_graph, GraphState
    _HAS_GRAPH = True
except ImportError:
    _HAS_GRAPH = False

__all__ = [
    "BaseAgent",
    "AgentContext",
    "AgentResult",
    "LiteratureMiningAgent",
    "HypothesisGeneratorAgent",
    "ReportWriterAgent",
    "DataProfilingAgent",
    "GeoExpertAgent",
    "OrchestratorAgent",
    "HumanFeedbackAgent",
    "CriticAgent",
    "ExperimentDesignerAgent",
    "DebateAgent",
]

if _HAS_GRAPH:
    __all__.extend(["build_graph", "run_graph", "GraphState"])
