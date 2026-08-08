"""CSV / Excel 测井数据解析器。

读取测井曲线、地层参数、孔隙度、渗透率、含油气性等字段。
统一字段名称与单位，进行数据质量检查。
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from loguru import logger


# ===== 测井字段标准化映射 =====
# 兼容中英文命名
WELL_LOG_FIELD_ALIASES: dict[str, list[str]] = {
    "DEPTH": ["depth", "dept", "md", "measured_depth", "深度", "井深"],
    "GR": ["gr", "gamma_ray", "伽马", "自然伽马"],
    "RT": ["rt", "resistivity", "rild", "rd", "深电阻率", "电阻率"],
    "AC": ["ac", "dt", "sonic", "声波", "声波时差"],
    "CNL": ["cnl", "nphi", "neutron", "中子", "补偿中子"],
    "DEN": ["den", "rhob", "density", "密度", "体积密度"],
    "CAL": ["cal", "cali", "caliper", "井径"],
    "SP": ["sp", "spontaneous_potential", "自然电位"],
    "POROSITY": ["porosity", "phi", "孔隙度"],
    "PERMEABILITY": ["permeability", "perm", "k", "渗透率"],
    "SATURATION": ["saturation", "sw", "含油饱和度", "含水饱和度"],
}

# 标准单位
WELL_LOG_UNITS: dict[str, str] = {
    "DEPTH": "m",
    "GR": "gAPI",
    "RT": "ohm·m",
    "AC": "us/ft",
    "CNL": "v/v",
    "DEN": "g/cm³",
    "CAL": "in",
    "SP": "mV",
    "POROSITY": "%",
    "PERMEABILITY": "mD",
    "SATURATION": "%",
}


@dataclass
class ParsedCSV:
    """CSV/Excel 解析结果。"""

    columns: list[str] = field(default_factory=list)
    # 标准化后的字段名
    standardized_columns: dict[str, str] = field(default_factory=dict)
    row_count: int = 0
    sample_rows: list[dict[str, Any]] = field(default_factory=list)
    # 前 10 行样本
    statistics: dict[str, dict[str, float]] = field(default_factory=dict)
    # 每列统计：{min, max, mean, std, missing_count}
    missing_values: dict[str, int] = field(default_factory=dict)
    anomalies: list[str] = field(default_factory=list)
    # 识别出的异常
    metadata: dict[str, Any] = field(default_factory=dict)
    # 数据类型：well_log / formation_param / production / unknown
    data_type: str = "unknown"

    def to_dict(self) -> dict[str, Any]:
        return {
            "columns": self.columns,
            "standardized_columns": self.standardized_columns,
            "row_count": self.row_count,
            "sample_rows": self.sample_rows,
            "statistics": self.statistics,
            "missing_values": self.missing_values,
            "anomalies": self.anomalies,
            "metadata": self.metadata,
            "data_type": self.data_type,
        }


def parse_csv(
    file_path: str | Path,
    max_sample_rows: int = 10,
) -> dict[str, Any]:
    """解析 CSV / Excel 文件。

    Args:
        file_path: 文件路径（.csv / .xlsx / .xls）
        max_sample_rows: 返回的样本行数

    Returns:
        解析结果字典
    """
    file_path = Path(file_path)
    if not file_path.exists():
        raise FileNotFoundError(f"CSV/Excel 文件不存在: {file_path}")

    logger.info(f"开始解析 CSV/Excel: {file_path.name}")
    parsed = ParsedCSV()

    try:
        import pandas as pd

        suffix = file_path.suffix.lower()
        if suffix in (".xlsx", ".xls"):
            df = pd.read_excel(str(file_path))
        else:
            df = pd.read_csv(str(file_path))

        parsed.columns = [str(c) for c in df.columns]
        parsed.row_count = len(df)

        # 标准化字段名
        parsed.standardized_columns = _standardize_columns(df.columns)
        parsed.data_type = _detect_data_type(parsed.standardized_columns)

        # 样本行
        parsed.sample_rows = df.head(max_sample_rows).fillna("").to_dict(orient="records")
        # 转 numpy 为原生类型
        for row in parsed.sample_rows:
            for k, v in row.items():
                if hasattr(v, "item"):
                    row[k] = v.item()

        # 统计
        parsed.statistics = _compute_statistics(df)
        parsed.missing_values = {
            col: int(df[col].isna().sum()) for col in df.columns
        }
        parsed.anomalies = _detect_anomalies(df, parsed.standardized_columns)

        parsed.metadata = {
            "file_type": suffix.lstrip("."),
            "original_columns": list(df.columns),
            "dtypes": {c: str(t) for c, t in df.dtypes.items()},
        }

        logger.info(
            f"CSV 解析完成: {file_path.name} | 行={parsed.row_count} | "
            f"列={len(parsed.columns)} | 类型={parsed.data_type} | "
            f"异常={len(parsed.anomalies)}"
        )
        return parsed.to_dict()

    except Exception as e:
        logger.error(f"CSV 解析失败: {e}")
        raise


def _standardize_columns(columns) -> dict[str, str]:
    """将列名标准化为统一字段。

    Returns:
        {原始列名: 标准字段名}
    """
    result: dict[str, str] = {}
    for col in columns:
        col_lower = str(col).lower().strip()
        matched = False
        for standard, aliases in WELL_LOG_FIELD_ALIASES.items():
            if col_lower in aliases:
                result[str(col)] = standard
                matched = True
                break
        if not matched:
            result[str(col)] = str(col)
    return result


def _detect_data_type(standardized: dict[str, str]) -> str:
    """根据标准化字段判断数据类型。"""
    standard_set = set(standardized.values())
    well_log_fields = {"DEPTH", "GR", "RT", "AC", "CNL", "DEN", "CAL", "SP"}
    formation_fields = {"POROSITY", "PERMEABILITY", "SATURATION"}

    if standard_set & well_log_fields:
        return "well_log"
    if standard_set & formation_fields:
        return "formation_param"
    return "unknown"


def _compute_statistics(df) -> dict[str, dict[str, float]]:
    """计算数值列的统计信息。"""
    stats: dict[str, dict[str, float]] = {}
    for col in df.columns:
        try:
            numeric = df[col].dropna()
            if numeric.empty:
                continue
            # 尝试转数值
            numeric = numeric.astype(float, errors="ignore")
            if not hasattr(numeric, "mean"):
                continue
            stats[str(col)] = {
                "min": float(numeric.min()),
                "max": float(numeric.max()),
                "mean": float(numeric.mean()),
                "std": float(numeric.std()) if len(numeric) > 1 else 0.0,
            }
        except (ValueError, TypeError):
            continue
    return stats


def _detect_anomalies(df, standardized: dict[str, str]) -> list[str]:
    """检测数据异常。"""
    anomalies: list[str] = []

    # 缺失值检查
    for col in df.columns:
        missing = int(df[col].isna().sum())
        if missing > 0:
            pct = missing / len(df) * 100 if len(df) > 0 else 0
            if pct > 30:
                anomalies.append(
                    f"字段 '{col}' 缺失 {missing} 个值（{pct:.1f}%），建议补全或剔除"
                )

    # 数值异常检查
    for col, standard in standardized.items():
        if standard == "GR":
            try:
                gr = df[col].dropna().astype(float)
                if not gr.empty:
                    if gr.max() > 500:
                        anomalies.append(f"GR 列 '{col}' 最大值 {gr.max():.1f} 超出常规范围（0-500 gAPI）")
                    if gr.min() < 0:
                        anomalies.append(f"GR 列 '{col}' 出现负值，可能存在数据错误")
            except (ValueError, TypeError):
                pass
        elif standard == "RT":
            try:
                rt = df[col].dropna().astype(float)
                if not rt.empty:
                    if rt.max() > 10000:
                        anomalies.append(f"RT 列 '{col}' 最大值 {rt.max():.1f} 异常偏高")
            except (ValueError, TypeError):
                pass
        elif standard == "DEPTH":
            try:
                depth = df[col].dropna().astype(float)
                if not depth.empty and depth.duplicated().any():
                    anomalies.append(f"DEPTH 列 '{col}' 存在重复深度点")
            except (ValueError, TypeError):
                pass

    return anomalies
