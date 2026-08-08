"""PDF 文献解析器。

使用 pdfplumber 提取文本、表格、章节，并尝试结构化整理。
失败时回退到 pypdf。
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from loguru import logger


@dataclass
class ParsedPDF:
    """PDF 解析结果。"""

    title: str = ""
    authors: list[str] = field(default_factory=list)
    abstract: str = ""
    sections: list[dict[str, Any]] = field(default_factory=list)
    # [{"heading": "...", "content": "..."}]
    full_text: str = ""
    tables: list[list[list[str]]] = field(default_factory=list)
    # 每个表格是二维字符串数组
    references: list[str] = field(default_factory=list)
    page_count: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "authors": self.authors,
            "abstract": self.abstract,
            "sections": self.sections,
            "full_text": self.full_text,
            "tables": self.tables,
            "references": self.references,
            "page_count": self.page_count,
            "metadata": self.metadata,
        }


def parse_pdf(file_path: str | Path) -> dict[str, Any]:
    """解析 PDF 文件，返回结构化内容。

    Args:
        file_path: PDF 文件路径

    Returns:
        解析结果字典
    """
    file_path = Path(file_path)
    if not file_path.exists():
        raise FileNotFoundError(f"PDF 文件不存在: {file_path}")

    logger.info(f"开始解析 PDF: {file_path.name}")
    parsed = ParsedPDF()

    # ===== 主解析：pdfplumber =====
    try:
        import pdfplumber

        full_text_parts: list[str] = []
        with pdfplumber.open(str(file_path)) as pdf:
            parsed.page_count = len(pdf.pages)
            for i, page in enumerate(pdf.pages):
                text = page.extract_text() or ""
                full_text_parts.append(text)

                # 提取表格（每页前 5 个）
                tables = page.extract_tables() or []
                for t in tables[:5]:
                    if t:
                        parsed.tables.append([[str(c) if c else "" for c in row] for row in t])

            parsed.full_text = "\n\n".join(full_text_parts)

        # 提取结构化字段
        _extract_structure(parsed)

        logger.info(
            f"PDF 解析完成: {file_path.name} | 页数={parsed.page_count} | "
            f"章节={len(parsed.sections)} | 表格={len(parsed.tables)} | "
            f"参考文献={len(parsed.references)}"
        )
        return parsed.to_dict()

    except Exception as e:
        logger.warning(f"pdfplumber 解析失败，回退到 pypdf: {e}")

    # ===== 回退：pypdf =====
    try:
        from pypdf import PdfReader

        reader = PdfReader(str(file_path))
        parsed.page_count = len(reader.pages)
        parsed.full_text = "\n\n".join(
            (page.extract_text() or "") for page in reader.pages
        )
        # 尝试从元数据获取标题
        meta = reader.metadata
        if meta and meta.title:
            parsed.title = meta.title
        _extract_structure(parsed)
        logger.info(
            f"PDF 解析完成（pypdf 回退）: {file_path.name} | 页数={parsed.page_count}"
        )
        return parsed.to_dict()

    except Exception as e:
        logger.error(f"PDF 解析失败: {e}")
        raise


def _extract_structure(parsed: ParsedPDF) -> None:
    """从全文中提取标题、作者、摘要、章节、参考文献。"""
    text = parsed.full_text
    if not text.strip():
        return

    lines = [line.strip() for line in text.split("\n") if line.strip()]

    # 标题：取第一行较短的（< 100 字符）
    if not parsed.title and lines:
        for line in lines[:5]:
            if 5 < len(line) < 100 and not line.endswith((".", "。")):
                parsed.title = line
                break

    # 摘要：查找 Abstract / 摘要
    if not parsed.abstract:
        abstract = _extract_between(text, ["摘要", "Abstract", "ABSTRACT"], ["关键词", "Keywords", "Key words", "1. 引言", "1 Introduction"])
        if abstract:
            parsed.abstract = abstract[:2000]

    # 章节：匹配 "1. xxx" / "1 xxx" / "一、xxx"
    import re

    section_pattern = re.compile(
        r"^(?:第[一二三四五六七八九十]+[章节部分]|[一二三四五六七八九十]+、|\d+\.?\s+)\s*(.+)$"
    )
    current_heading: str | None = None
    current_content: list[str] = []

    for line in lines:
        m = section_pattern.match(line)
        if m and len(line) < 80:
            if current_heading:
                parsed.sections.append(
                    {"heading": current_heading, "content": "\n".join(current_content)}
                )
            current_heading = line
            current_content = []
        else:
            if current_heading:
                current_content.append(line)
    if current_heading:
        parsed.sections.append(
            {"heading": current_heading, "content": "\n".join(current_content)}
        )

    # 参考文献：匹配 "References" / "参考文献"
    ref_section = _extract_between(
        text,
        ["参考文献", "References", "REFERENCES", "Bibliography"],
        None,
    )
    if ref_section:
        ref_lines = [
            l.strip()
            for l in ref_section.split("\n")
            if l.strip() and (l.strip()[0].isdigit() or l.strip().startswith("["))
        ]
        parsed.references = ref_lines[:50]


def _extract_between(
    text: str,
    start_keywords: list[str],
    end_keywords: list[str] | None,
) -> str:
    """提取 start_keyword 与 end_keyword 之间的文本。"""
    start_idx = -1
    for kw in start_keywords:
        idx = text.find(kw)
        if idx >= 0:
            start_idx = idx + len(kw)
            break
    if start_idx < 0:
        return ""

    end_idx = len(text)
    if end_keywords:
        for kw in end_keywords:
            idx = text.find(kw, start_idx)
            if idx >= 0 and idx < end_idx:
                end_idx = idx
    return text[start_idx:end_idx].strip()
