"""文本报告解析器。

抽取盆地、层系、岩性、构造、储层、烃源岩、盖层、圈闭等地质实体。
基于规则匹配 + 关键词词典。
"""

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from loguru import logger


# ===== 地质实体关键词词典 =====
GEO_ENTITY_PATTERNS: dict[str, list[str]] = {
    "盆地": ["盆地", "坳陷", "凹陷", "隆起", "斜坡"],
    "层系": ["系", "统", "组", "段", "层", "界"],
    "岩性": [
        "碳酸盐岩", "砂岩", "泥岩", "页岩", "灰岩", "白云岩",
        "砾岩", "粉砂岩", "泥灰岩", "生物礁", "颗粒灰岩",
    ],
    "构造": ["断层", "背斜", "向斜", "裂缝", "褶皱", "构造转换带", "走滑"],
    "储层": ["储层", "储集层", "孔隙", "溶蚀孔洞", "裂缝带", "甜点区"],
    "烃源岩": ["烃源岩", "生油岩", "源岩"],
    "盖层": ["盖层", "封闭层"],
    "圈闭": ["圈闭", "构造圈闭", "岩性圈闭", "复合圈闭"],
    "运移": ["运移", "充注", "油气充注"],
    "保存条件": ["保存", "盖层封闭", "后期改造"],
}


@dataclass
class ParsedText:
    """文本解析结果。"""

    content: str = ""
    entities: dict[str, list[str]] = field(default_factory=dict)
    # 各类实体提取出的具体值
    sentences: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "content": self.content,
            "entities": self.entities,
            "sentences": self.sentences,
            "metadata": self.metadata,
        }


def parse_text(file_path: str | Path) -> dict[str, Any]:
    """解析文本文件，提取地质实体。

    Args:
        file_path: 文本文件路径

    Returns:
        解析结果字典
    """
    file_path = Path(file_path)
    if not file_path.exists():
        raise FileNotFoundError(f"文本文件不存在: {file_path}")

    logger.info(f"开始解析文本: {file_path.name}")

    content = file_path.read_text(encoding="utf-8", errors="ignore")
    parsed = ParsedText(content=content)

    # 实体提取
    parsed.entities = _extract_entities(content)

    # 句子切分（保留关键句）
    parsed.sentences = _split_sentences(content, max_count=50)

    parsed.metadata = {
        "char_count": len(content),
        "line_count": content.count("\n") + 1,
        "entity_count": sum(len(v) for v in parsed.entities.values()),
    }

    logger.info(
        f"文本解析完成: {file_path.name} | 字符={parsed.metadata['char_count']} | "
        f"实体={parsed.metadata['entity_count']}"
    )
    return parsed.to_dict()


def _extract_entities(text: str) -> dict[str, list[str]]:
    """从文本中提取地质实体。"""
    entities: dict[str, list[str]] = {}

    for category, keywords in GEO_ENTITY_PATTERNS.items():
        found: list[str] = []
        for kw in keywords:
            # 匹配关键词及其上下文（前后各 10 字符）
            pattern = re.compile(rf"(.{{0,15}}{re.escape(kw)}.{{0,15}})")
            for m in pattern.finditer(text):
                snippet = m.group(1).strip().replace("\n", " ")
                if snippet not in found:
                    found.append(snippet)
        entities[category] = found[:20]  # 每类最多保留 20 条

    return entities


def _split_sentences(text: str, max_count: int = 50) -> list[str]:
    """切分句子，优先保留含地质关键词的关键句。"""
    # 中文断句
    raw_sentences = re.split(r"[。！？\n]+", text)
    cleaned = [s.strip() for s in raw_sentences if s.strip()]

    # 关键句优先
    all_keywords = [kw for kws in GEO_ENTITY_PATTERNS.values() for kw in kws]
    key_sentences = [
        s for s in cleaned if any(kw in s for kw in all_keywords)
    ]
    if len(key_sentences) >= max_count:
        return key_sentences[:max_count]
    # 不足则补充其他句
    for s in cleaned:
        if s not in key_sentences:
            key_sentences.append(s)
            if len(key_sentences) >= max_count:
                break
    return key_sentences
