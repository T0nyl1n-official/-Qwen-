"""评估脚本 — 智策深源（油气勘探 AI Scientist 工作台）。

运行方式：
    python evaluate.py

脚本功能：
    1. 提供 3 个核心评估函数：
       - evaluate_metrics(y_true, y_pred): 计算 F1, Precision, Recall, AUC-ROC
       - compute_iou(pred_box, true_box): 计算两个边界框的 IOU
       - summarize_results(results_dict): 将结果汇总为 Markdown 表格
    2. 读取 experiments/sample_results.json，生成评估报告
    3. 报告保存到 experiments/results/evaluation_report.md

依赖：
    - numpy（必须）
    - scikit-learn（可选；缺失时使用手动实现的指标计算）
"""

import json
import sys
from pathlib import Path
from typing import Sequence

import numpy as np
from loguru import logger

# ===== 日志配置 =====
logger.remove()
logger.add(
    sys.stderr,
    level="INFO",
    format="<green>{time:HH:mm:ss}</green> | <level>{level:<7}</level> | {message}",
)

# ===== 路径配置 =====
# 当前脚本位于 backend/experiments/evaluate.py
SCRIPT_DIR = Path(__file__).resolve().parent
RESULTS_DIR = SCRIPT_DIR / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

SAMPLE_RESULTS_PATH = SCRIPT_DIR / "sample_results.json"
REPORT_PATH = RESULTS_DIR / "evaluation_report.md"

# ===== sklearn 可用性检测 =====
try:
    from sklearn.metrics import (
        f1_score,
        precision_score,
        recall_score,
        roc_auc_score,
    )

    SKLEARN_AVAILABLE = True
except ImportError:  # pragma: no cover - 降级路径
    SKLEARN_AVAILABLE = False
    logger.warning(
        "未检测到 scikit-learn，将使用手动实现的指标计算（AUC 退化为 TPR/TNR 近似）。"
        "如需精确 AUC，请执行: pip install scikit-learn"
    )


# ===== 核心评估函数 =====
def evaluate_metrics(y_true: Sequence, y_pred: Sequence) -> dict:
    """计算二分类评估指标：F1, Precision, Recall, AUC-ROC。

    Args:
        y_true: 真实标签序列（0/1）
        y_pred: 预测标签序列（0/1）

    Returns:
        {"f1", "precision", "recall", "auc"} 四项指标，均保留 4 位小数。
        sklearn 缺失时 AUC 退化为 (TPR + TNR) / 2 的近似估计。
    """
    y_true = np.asarray(y_true).astype(int)
    y_pred = np.asarray(y_pred).astype(int)

    if SKLEARN_AVAILABLE:
        f1 = float(f1_score(y_true, y_pred, zero_division=0))
        precision = float(precision_score(y_true, y_pred, zero_division=0))
        recall = float(recall_score(y_true, y_pred, zero_division=0))
        # AUC 通常需要概率分数；此处以预测标签作为简易分数（仅作演示）
        try:
            auc = (
                float(roc_auc_score(y_true, y_pred))
                if len(set(y_true.tolist())) > 1
                else 0.5
            )
        except Exception:
            auc = 0.5
    else:
        # 手动计算混淆矩阵衍生指标
        tp = float(np.sum((y_true == 1) & (y_pred == 1)))
        fp = float(np.sum((y_true == 0) & (y_pred == 1)))
        fn = float(np.sum((y_true == 1) & (y_pred == 0)))
        tn = float(np.sum((y_true == 0) & (y_pred == 0)))
        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (
            2 * precision * recall / (precision + recall)
            if (precision + recall) > 0
            else 0.0
        )
        # AUC 近似：(TPR + TNR) / 2
        tpr = recall
        tnr = tn / (tn + fp) if (tn + fp) > 0 else 0.0
        auc = (tpr + tnr) / 2.0

    return {
        "f1": round(f1, 4),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "auc": round(auc, 4),
    }


def compute_iou(
    pred_box: Sequence[float], true_box: Sequence[float]
) -> float:
    """计算两个边界框的 IOU（Intersection Over Union）。

    用于评估甜点区预测框与试油区真实框的重合度。

    Args:
        pred_box: 预测框 [x1, y1, x2, y2]
        true_box: 真实框 [x1, y1, x2, y2]

    Returns:
        IOU 值（0-1），无交集时返回 0.0
    """
    pred = np.asarray(pred_box, dtype=float)
    true = np.asarray(true_box, dtype=float)

    # 交集坐标
    x1 = max(pred[0], true[0])
    y1 = max(pred[1], true[1])
    x2 = min(pred[2], true[2])
    y2 = min(pred[3], true[3])

    inter_w = max(0.0, x2 - x1)
    inter_h = max(0.0, y2 - y1)
    inter_area = inter_w * inter_h

    pred_area = max(0.0, pred[2] - pred[0]) * max(0.0, pred[3] - pred[1])
    true_area = max(0.0, true[2] - true[0]) * max(0.0, true[3] - true[1])

    union_area = pred_area + true_area - inter_area
    if union_area <= 0:
        return 0.0
    return float(inter_area / union_area)


def summarize_results(results_dict: dict) -> str:
    """将实验结果汇总为 Markdown 表格。

    Args:
        results_dict: 实验结果字典，需含 methods 字段；
                      每个 method 包含 f1/precision/recall/auc

    Returns:
        Markdown 表格字符串
    """
    methods = results_dict.get("methods", {})

    lines = [
        "| 方法 | F1 | Precision | Recall | AUC |",
        "|------|------|-----------|--------|-----|",
    ]
    for name, m in methods.items():
        f1 = m.get("f1", "N/A")
        p = m.get("precision", "N/A")
        r = m.get("recall", "N/A")
        a = m.get("auc", "N/A")
        lines.append(f"| {name} | {f1} | {p} | {r} | {a} |")
    return "\n".join(lines)


# ===== 报告生成 =====
def generate_report(
    sample_path: Path = SAMPLE_RESULTS_PATH,
    out_path: Path = REPORT_PATH,
) -> Path:
    """读取示例结果，生成评估报告（Markdown）。

    Args:
        sample_path: 示例结果 JSON 路径
        out_path: 评估报告输出路径

    Returns:
        生成的报告文件路径
    """
    if not sample_path.exists():
        raise FileNotFoundError(f"示例结果文件不存在: {sample_path}")

    with open(sample_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    logger.info(f"已载入示例结果: {sample_path.name}")

    md_lines: list[str] = []
    md_lines.append(f"# 评估报告 — {data.get('experiment_name', '未命名实验')}")
    md_lines.append("")
    md_lines.append(f"**生成日期**：{data.get('date', 'N/A')}")
    md_lines.append("")

    # 1. 数据集概览
    ds = data.get("dataset", {})
    md_lines.append("## 1. 数据集概览")
    md_lines.append("")
    md_lines.append(f"- 井数：{ds.get('wells', 'N/A')}")
    md_lines.append(f"- 总样本数：{ds.get('total_samples', 'N/A')}")
    md_lines.append(f"- 正样本占比：{ds.get('positive_ratio', 'N/A')}")
    md_lines.append(f"- 深度范围：{ds.get('depth_range', 'N/A')}")
    md_lines.append("")

    # 2. 方法对比
    md_lines.append("## 2. 方法对比（F1 / Precision / Recall / AUC）")
    md_lines.append("")
    md_lines.append(summarize_results(data))
    md_lines.append("")

    # 3. 消融实验
    ablation = data.get("ablation", {})
    if ablation:
        md_lines.append("## 3. 消融实验")
        md_lines.append("")
        md_lines.append("| 配置 | F1 | ΔF1（相对 full_model） |")
        md_lines.append("|------|------|------------------------|")
        full_f1 = ablation.get("full_model", {}).get("f1", 0)
        for name, m in ablation.items():
            f1 = m.get("f1", "N/A")
            if isinstance(f1, (int, float)) and isinstance(full_f1, (int, float)):
                delta = f1 - full_f1
                md_lines.append(
                    f"| {name} | {f1} | {delta:+.2f} |"
                )
            else:
                md_lines.append(f"| {name} | {f1} | N/A |")
        md_lines.append("")

    # 4. 结论
    conclusion = data.get("conclusion", "")
    if conclusion:
        md_lines.append("## 4. 结论")
        md_lines.append("")
        md_lines.append(f"> {conclusion}")
        md_lines.append("")

    # 5. IOU 计算演示
    md_lines.append("## 5. IOU 计算演示")
    md_lines.append("")
    md_lines.append(
        "以下为 `compute_iou` 函数的演示样例（甜点区预测框 vs 试油区真实框）："
    )
    demo_iou = compute_iou([100, 200, 300, 400], [150, 250, 350, 450])
    md_lines.append("")
    md_lines.append(f"- 预测框：`[100, 200, 300, 400]`")
    md_lines.append(f"- 真实框：`[150, 250, 350, 450]`")
    md_lines.append(f"- IOU = **{demo_iou:.4f}**")
    md_lines.append("")

    out_path.write_text("\n".join(md_lines), encoding="utf-8")
    logger.info(f"评估报告已生成: {out_path}")
    return out_path


if __name__ == "__main__":
    logger.info("智策深源 — 评估脚本启动")
    try:
        generate_report()
        logger.info("评估完成 ✅")
    except Exception as e:
        logger.error(f"评估失败: {e}")
        sys.exit(1)
