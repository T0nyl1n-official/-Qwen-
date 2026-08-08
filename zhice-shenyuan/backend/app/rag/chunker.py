"""文档分块策略。

将解析后的文件内容切分为适合 RAG 检索的文本块。

分块策略：
- PDF：按章节/段落切分，保留章节标题
- CSV：按字段统计摘要切分
- 文本：按段落切分，带重叠窗口
- 通用：按固定长度切分（默认 500 字符，重叠 50 字符）
"""

import re
from dataclasses import dataclass, field
from typing import Any

from loguru import logger


@dataclass
class ChunkResult:
    """单个分块结果。"""

    chunk_index: int
    section: str  # 所属章节
    content: str  # 分块文本
    metadata: dict[str, Any] = field(default_factory=dict)


# 默认分块参数
DEFAULT_CHUNK_SIZE = 500
DEFAULT_OVERLAP = 50
MIN_CHUNK_SIZE = 50


def chunk_parsed_file(
    file_id: str,
    filename: str,
    file_type: str,
    parsed: dict[str, Any],
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    overlap: int = DEFAULT_OVERLAP,
) -> list[ChunkResult]:
    """根据文件类型选择分块策略。

    Args:
        file_id: 文件 ID
        filename: 文件名
        file_type: 文件类型 (pdf/csv/text/image)
        parsed: 解析结果字典
        chunk_size: 目标分块字符数
        overlap: 重叠字符数

    Returns:
        分块结果列表
    """
    if not parsed:
        return []

    try:
        if file_type == "pdf":
            return _chunk_pdf(parsed, chunk_size, overlap)
        elif file_type in ("csv", "excel"):
            return _chunk_csv(parsed, chunk_size, overlap)
        elif file_type == "text":
            return _chunk_text(parsed, chunk_size, overlap)
        elif file_type == "image":
            return _chunk_image(parsed)
        else:
            return _chunk_generic(parsed, chunk_size, overlap)
    except Exception as e:
        logger.warning(f"分块失败 {filename}: {e}")
        # 回退到通用分块
        return _chunk_generic(parsed, chunk_size, overlap)


def _chunk_pdf(
    parsed: dict[str, Any],
    chunk_size: int,
    overlap: int,
) -> list[ChunkResult]:
    """PDF 文档分块：按章节/段落切分。"""
    chunks: list[ChunkResult] = []
    idx = 0

    # PDF 解析结果通常包含 sections 或 full_text
    sections = parsed.get("sections", [])
    if sections:
        for sec in sections:
            sec_title = sec.get("title", "") if isinstance(sec, dict) else ""
            sec_content = sec.get("content", "") if isinstance(sec, dict) else str(sec)
            if not sec_content.strip():
                continue
            # 对章节内容进行滑动窗口切分
            for piece in _sliding_window(sec_content, chunk_size, overlap):
                chunks.append(
                    ChunkResult(
                        chunk_index=idx,
                        section=sec_title or "未命名章节",
                        content=piece,
                        metadata={"source_type": "pdf", "section": sec_title},
                    )
                )
                idx += 1
    else:
        # 回退到全文切分
        full_text = parsed.get("full_text", "") or parsed.get("text", "")
        if full_text:
            for piece in _sliding_window(full_text, chunk_size, overlap):
                chunks.append(
                    ChunkResult(
                        chunk_index=idx,
                        section="全文",
                        content=piece,
                        metadata={"source_type": "pdf"},
                    )
                )
                idx += 1

    # 保存参考文献作为独立分块
    references = parsed.get("references", [])
    if references:
        ref_text = "\n".join(
            f"- {r.get('title', '')} ({r.get('year', '')}) {r.get('doi', '')}"
            for r in references if isinstance(r, dict)
        )
        if ref_text.strip():
            chunks.append(
                ChunkResult(
                    chunk_index=idx,
                    section="参考文献",
                    content=ref_text,
                    metadata={"source_type": "pdf", "section": "参考文献"},
                )
            )

    logger.debug(f"PDF 分块完成: {len(chunks)} 个块")
    return chunks


def _chunk_csv(
    parsed: dict[str, Any],
    chunk_size: int,
    overlap: int,
) -> list[ChunkResult]:
    """CSV 数据分块：按字段摘要和统计信息切分。"""
    chunks: list[ChunkResult] = []
    idx = 0

    # 字段摘要
    columns = parsed.get("columns", [])
    if columns:
        col_desc = "数据字段说明：\n"
        for col in columns:
            if isinstance(col, dict):
                col_desc += f"- {col.get('name', '')}: {col.get('description', col.get('type', ''))}\n"
            else:
                col_desc += f"- {col}\n"
        chunks.append(
            ChunkResult(
                chunk_index=idx,
                section="字段说明",
                content=col_desc,
                metadata={"source_type": "csv"},
            )
        )
        idx += 1

    # 统计摘要
    stats = parsed.get("statistics", {})
    if stats:
        stat_text = "数据统计摘要：\n"
        for col_name, col_stats in stats.items():
            if isinstance(col_stats, dict):
                stat_text += f"- {col_name}: 均值={col_stats.get('mean', 'N/A')}, "
                stat_text += f"标准差={col_stats.get('std', 'N/A')}, "
                stat_text += f"最小值={col_stats.get('min', 'N/A')}, "
                stat_text += f"最大值={col_stats.get('max', 'N/A')}\n"
        if stat_text.strip():
            chunks.append(
                ChunkResult(
                    chunk_index=idx,
                    section="统计摘要",
                    content=stat_text,
                    metadata={"source_type": "csv"},
                )
            )
            idx += 1

    # 数据样本（前 20 行）
    sample_rows = parsed.get("sample_rows", [])
    if sample_rows:
        sample_text = "数据样本（前20行）：\n"
        for row in sample_rows[:20]:
            sample_text += f"{row}\n"
        chunks.append(
            ChunkResult(
                chunk_index=idx,
                section="数据样本",
                content=sample_text,
                metadata={"source_type": "csv", "row_count": len(sample_rows)},
            )
        )
        idx += 1

    logger.debug(f"CSV 分块完成: {len(chunks)} 个块")
    return chunks


def _chunk_text(
    parsed: dict[str, Any],
    chunk_size: int,
    overlap: int,
) -> list[ChunkResult]:
    """文本文档分块：按段落切分，带重叠。"""
    text = parsed.get("text", "") or parsed.get("content", "")
    if not text.strip():
        return []

    # 按段落分割
    paragraphs = re.split(r"\n\s*\n", text)
    chunks: list[ChunkResult] = []
    idx = 0
    current_section = ""

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue

        # 检测章节标题（简短行，以数字或关键词开头）
        if len(para) < 30 and re.match(r"^(第[一二三四五六七八九十\d]+[章节]|[一二三四五六七八九十]+、|\d+[.\s])", para):
            current_section = para
            continue

        # 滑动窗口切分
        if len(para) > chunk_size:
            for piece in _sliding_window(para, chunk_size, overlap):
                chunks.append(
                    ChunkResult(
                        chunk_index=idx,
                        section=current_section or "正文",
                        content=piece,
                        metadata={"source_type": "text"},
                    )
                )
                idx += 1
        else:
            chunks.append(
                ChunkResult(
                    chunk_index=idx,
                    section=current_section or "正文",
                    content=para,
                    metadata={"source_type": "text"},
                )
            )
            idx += 1

    logger.debug(f"文本分块完成: {len(chunks)} 个块")
    return chunks


def _chunk_image(parsed: dict[str, Any]) -> list[ChunkResult]:
    """图像解析结果分块。"""
    description = parsed.get("description", "") or parsed.get("caption", "")
    if not description:
        return []

    return [
        ChunkResult(
            chunk_index=0,
            section="图像描述",
            content=description,
            metadata={"source_type": "image"},
        )
    ]


def _chunk_generic(
    parsed: dict[str, Any],
    chunk_size: int,
    overlap: int,
) -> list[ChunkResult]:
    """通用分块：将整个解析结果转为文本后滑动窗口切分。"""
    import json

    text = json.dumps(parsed, ensure_ascii=False, indent=2)
    if not text.strip():
        return []

    chunks: list[ChunkResult] = []
    for idx, piece in enumerate(_sliding_window(text, chunk_size, overlap)):
        chunks.append(
            ChunkResult(
                chunk_index=idx,
                section="通用",
                content=piece,
                metadata={"source_type": "generic"},
            )
        )
    return chunks


def _sliding_window(text: str, chunk_size: int, overlap: int) -> list[str]:
    """滑动窗口切分文本。

    Args:
        text: 待切分文本
        chunk_size: 块大小
        overlap: 重叠大小

    Returns:
        文本块列表
    """
    if len(text) <= chunk_size:
        return [text]

    pieces: list[str] = []
    step = chunk_size - overlap
    if step <= 0:
        step = chunk_size

    start = 0
    while start < len(text):
        end = start + chunk_size
        piece = text[start:end]
        if len(piece) >= MIN_CHUNK_SIZE:
            pieces.append(piece)
        start += step

    return pieces
