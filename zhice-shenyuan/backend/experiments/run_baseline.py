"""基线实验脚本 — 智策深源（油气勘探 AI Scientist 工作台）。

运行方式：
    python run_baseline.py

脚本功能：
    1. 读取 examples/sample_well_log.csv 测井数据
       （字段：DEPTH, GR, RT, AC, DEN, CNL）
    2. 实现 4 个对比方法用于假设验证实验的可复现性演示：
       - B1: 单一地震属性阈值法（GR 阈值识别）
       - B2: 传统测井解释（多曲线组合规则）
       - B3: 随机森林分类器（sklearn，甜点区二分类，
             标签用 GR>80 作为正样本代理）
       - B4: 耦合模型（随机森林 + 构造特征交互项，
             模拟断裂-热液-溶蚀耦合）
    3. 用 5 折交叉验证计算 F1-Score
    4. 输出各方法 F1 对比，并保存结果到 experiments/results/ 目录

依赖：
    - pandas, numpy, loguru（必须）
    - scikit-learn（可选；缺失时 B3/B4 自动降级，仅输出 B1/B2）
"""

import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from loguru import logger

# ===== 日志配置 =====
logger.remove()
logger.add(
    sys.stderr,
    level="INFO",
    format="<green>{time:HH:mm:ss}</green> | <level>{level:<7}</level> | {message}",
)

# ===== 路径配置 =====
# 当前脚本位于 backend/experiments/run_baseline.py
SCRIPT_DIR = Path(__file__).resolve().parent          # backend/experiments/
BACKEND_ROOT = SCRIPT_DIR.parent                       # backend/
PROJECT_ROOT = BACKEND_ROOT.parent                     # zhice-shenyuan/
EXAMPLES_DIR = PROJECT_ROOT / "examples"               # 示例数据目录
RESULTS_DIR = SCRIPT_DIR / "results"                   # 实验结果输出目录
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

# 测井数据文件路径
WELL_LOG_PATH = EXAMPLES_DIR / "sample_well_log.csv"

# ===== 实验参数 =====
LABEL_THRESHOLD = 80.0    # 正样本代理标签阈值：GR > 80 视为甜点区
B1_GR_THRESHOLD = 120.0   # B1 经验阈值（与标签阈值不同，模拟未校准基线）
N_SPLITS = 5              # 5 折交叉验证
RANDOM_SEED = 42          # 随机种子，保证可复现

# 基础特征列
FEATURE_COLS = ["GR", "RT", "AC", "CNL", "DEN"]
# 构造特征交互项列（模拟断裂-热液-溶蚀耦合）
INTERACTION_COLS = ["GR_RT", "GR_AC", "RT_AC", "AC_CNL", "DEN_CNL"]

# ===== sklearn 可用性检测 =====
try:
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.model_selection import StratifiedKFold
    from sklearn.metrics import f1_score

    SKLEARN_AVAILABLE = True
except ImportError:  # pragma: no cover - 降级路径
    SKLEARN_AVAILABLE = False
    logger.warning(
        "未检测到 scikit-learn，B3/B4 将自动降级（仅输出 B1/B2 结果）。"
        "如需完整对比，请执行: pip install scikit-learn"
    )


# ===== 数据与标签 =====
def load_well_log(path: Path = WELL_LOG_PATH) -> pd.DataFrame:
    """读取测井数据 CSV。

    Args:
        path: 测井数据文件路径

    Returns:
        包含 DEPTH, GR, RT, AC, DEN, CNL 等字段的 DataFrame
    """
    if not path.exists():
        raise FileNotFoundError(f"测井数据文件不存在: {path}")
    df = pd.read_csv(path)
    # 校验必要字段
    missing = [c for c in FEATURE_COLS if c not in df.columns]
    if missing:
        raise ValueError(f"测井数据缺少必要字段: {missing}")
    logger.info(
        f"已载入测井数据: {path.name} | 样本数={len(df)} | 字段={list(df.columns)}"
    )
    return df


def make_label(df: pd.DataFrame) -> np.ndarray:
    """根据 GR 阈值生成二分类标签（甜点区正样本代理）。

    Args:
        df: 测井数据 DataFrame

    Returns:
        0/1 标签数组，1 表示甜点区（GR > LABEL_THRESHOLD）
    """
    return (df["GR"] > LABEL_THRESHOLD).astype(int).to_numpy()


# ===== B1: 单一地震属性阈值法 =====
def predict_b1(df: pd.DataFrame) -> np.ndarray:
    """B1: 单一地震属性阈值法 — GR > B1_GR_THRESHOLD 视为甜点区。

    使用与标签阈值不同的经验阈值，模拟未校准的单一属性基线，
    体现"单因素识别"的局限性。
    """
    return (df["GR"] > B1_GR_THRESHOLD).astype(int).to_numpy()


# ===== B2: 传统测井解释（多曲线组合规则） =====
def predict_b2(df: pd.DataFrame) -> np.ndarray:
    """B2: 传统测井解释 — 多曲线组合规则。

    规则：同时满足以下三条判为甜点区
      - RT < 30   （低电阻，指示裂缝/溶蚀带）
      - AC > 75   （高声波时差，指示孔隙发育）
      - DEN < 2.60（低密度，指示次生孔隙）
    """
    rule = (
        (df["RT"] < 30.0)
        & (df["AC"] > 75.0)
        & (df["DEN"] < 2.60)
    )
    return rule.astype(int).to_numpy()


# ===== B4: 构造特征交互项 =====
def build_interaction_features(df: pd.DataFrame) -> pd.DataFrame:
    """构造特征交互项，模拟断裂-热液-溶蚀耦合。

    交互项含义：
      - GR_RT   : 自然伽马 × 电阻率（泥质+裂缝耦合）
      - GR_AC   : 自然伽马 × 声波时差（泥质+孔隙耦合）
      - RT_AC   : 电阻率 × 声波时差（裂缝+孔隙耦合）
      - AC_CNL  : 声波时差 × 中子孔隙度（孔隙度耦合）
      - DEN_CNL : 密度 × 中子孔隙度（岩性-孔隙耦合）
    """
    out = pd.DataFrame(index=df.index)
    out["GR_RT"] = df["GR"] * df["RT"]
    out["GR_AC"] = df["GR"] * df["AC"]
    out["RT_AC"] = df["RT"] * df["AC"]
    out["AC_CNL"] = df["AC"] * df["CNL"]
    out["DEN_CNL"] = df["DEN"] * df["CNL"]
    return out


# ===== F1 计算（手动兜底，保证脚本无 sklearn 时仍可运行 B1/B2） =====
def f1_manual(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """手动计算 F1-Score，不依赖 sklearn。"""
    y_true = np.asarray(y_true).astype(int)
    y_pred = np.asarray(y_pred).astype(int)
    tp = float(np.sum((y_true == 1) & (y_pred == 1)))
    fp = float(np.sum((y_true == 0) & (y_pred == 1)))
    fn = float(np.sum((y_true == 1) & (y_pred == 0)))
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    if precision + recall == 0:
        return 0.0
    return float(2 * precision * recall / (precision + recall))


def _f1(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """统一 F1 计算入口：优先用 sklearn，缺失时用手动实现。"""
    if SKLEARN_AVAILABLE:
        return float(f1_score(y_true, y_pred, zero_division=0))
    return f1_manual(y_true, y_pred)


# ===== 交叉验证 =====
def _cv_rule_based(
    df: pd.DataFrame, y: np.ndarray, predict_fn
) -> dict:
    """对规则方法做 5 折交叉验证。

    规则方法无学习参数，CV 等价于全数据评估，
    但仍按折统计 F1 以展示稳定性。
    """
    indices = np.arange(len(df))
    rng = np.random.RandomState(RANDOM_SEED)
    rng.shuffle(indices)
    folds = np.array_split(indices, N_SPLITS)

    f1_list = []
    for i, test_idx in enumerate(folds):
        df_test = df.iloc[test_idx]
        y_test = y[test_idx]
        y_pred = predict_fn(df_test)
        f1 = _f1(y_test, y_pred)
        f1_list.append(f1)
        logger.debug(f"  fold {i + 1}/{N_SPLITS} | F1={f1:.4f}")

    return {
        "f1": float(np.mean(f1_list)),
        "f1_std": float(np.std(f1_list)),
        "f1_per_fold": [round(f, 4) for f in f1_list],
    }


def _cv_rf(X: np.ndarray, y: np.ndarray) -> dict:
    """对随机森林做 5 折分层交叉验证。"""
    skf = StratifiedKFold(
        n_splits=N_SPLITS, shuffle=True, random_state=RANDOM_SEED
    )
    f1_list = []
    for i, (train_idx, test_idx) in enumerate(skf.split(X, y)):
        X_train, X_test = X[train_idx], X[test_idx]
        y_train, y_test = y[train_idx], y[test_idx]
        clf = RandomForestClassifier(
            n_estimators=100,
            max_depth=8,
            random_state=RANDOM_SEED,
            class_weight="balanced",
        )
        clf.fit(X_train, y_train)
        y_pred = clf.predict(X_test)
        f1 = float(f1_score(y_test, y_pred, zero_division=0))
        f1_list.append(f1)
        logger.debug(f"  fold {i + 1}/{N_SPLITS} | F1={f1:.4f}")

    return {
        "f1": float(np.mean(f1_list)),
        "f1_std": float(np.std(f1_list)),
        "f1_per_fold": [round(f, 4) for f in f1_list],
        "n_features": int(X.shape[1]),
    }


# ===== 实验主流程 =====
def run_experiment() -> dict:
    """运行 4 个方法的 5 折交叉验证实验。

    Returns:
        包含实验元信息与各方法 F1 结果的字典
    """
    df = load_well_log()
    y = make_label(df)
    pos_ratio = float(y.mean())
    logger.info(f"正样本占比: {pos_ratio:.2%}（GR > {LABEL_THRESHOLD}）")

    # 构造特征矩阵
    X_basic = df[FEATURE_COLS].to_numpy()
    X_inter = pd.concat(
        [df[FEATURE_COLS], build_interaction_features(df)], axis=1
    ).to_numpy()

    results: dict = {
        "experiment_name": "深层碳酸盐岩储层甜点区预测基线对比",
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "data_file": str(WELL_LOG_PATH.name),
        "n_samples": int(len(df)),
        "n_splits": N_SPLITS,
        "label_threshold": LABEL_THRESHOLD,
        "positive_ratio": pos_ratio,
        "sklearn_available": SKLEARN_AVAILABLE,
        "methods": {},
    }

    # B1: 单一地震属性阈值法
    logger.info("▶ 运行 B1: 单一地震属性阈值法（GR 阈值识别）")
    results["methods"]["B1_属性阈值法"] = _cv_rule_based(df, y, predict_b1)

    # B2: 传统测井解释
    logger.info("▶ 运行 B2: 传统测井解释（多曲线组合规则）")
    results["methods"]["B2_传统测井解释"] = _cv_rule_based(df, y, predict_b2)

    # B3: 随机森林
    if SKLEARN_AVAILABLE:
        logger.info("▶ 运行 B3: 随机森林分类器")
        results["methods"]["B3_随机森林"] = _cv_rf(X_basic, y)

        # B4: 耦合模型（RF + 构造特征交互项）
        logger.info("▶ 运行 B4: 耦合模型（RF + 构造特征交互项）")
        results["methods"]["B4_耦合模型_RF_构造交互"] = _cv_rf(X_inter, y)
    else:
        logger.warning("B3/B4 已跳过（scikit-learn 不可用）")
        results["methods"]["B3_随机森林"] = {
            "f1": None,
            "note": "sklearn 未安装，已跳过",
        }
        results["methods"]["B4_耦合模型_RF_构造交互"] = {
            "f1": None,
            "note": "sklearn 未安装，已跳过",
        }

    return results


def _print_summary(results: dict) -> None:
    """打印 F1 对比汇总到日志。"""
    logger.info("=" * 64)
    logger.info("F1-Score 对比（5 折交叉验证均值）")
    logger.info("=" * 64)
    for name, m in results["methods"].items():
        if m.get("f1") is None:
            logger.info(
                f"  {name:30s} | F1 = N/A（{m.get('note', '已跳过')}）"
            )
        else:
            logger.info(
                f"  {name:30s} | F1 = {m['f1']:.4f} ± {m.get('f1_std', 0):.4f}"
            )
    logger.info("=" * 64)


def _save_results(results: dict) -> Path:
    """保存结果 JSON 到 experiments/results/ 目录。"""
    out_file = RESULTS_DIR / (
        f"baseline_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    )
    out_file.write_text(
        json.dumps(results, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    logger.info(f"结果已保存: {out_file}")
    return out_file


if __name__ == "__main__":
    logger.info("智策深源 — 基线实验脚本启动")
    logger.info(f"数据文件: {WELL_LOG_PATH}")
    try:
        results = run_experiment()
        _print_summary(results)
        _save_results(results)
        logger.info("实验完成 ✅")
    except Exception as e:
        logger.error(f"实验失败: {e}")
        sys.exit(1)
