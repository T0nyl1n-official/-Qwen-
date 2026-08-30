"""报告导出服务。

支持 Markdown / JSON / PDF 三种格式。
PDF 导出使用 reportlab (无需系统级 cairo/pango 依赖) 。
"""

from datetime import datetime
from pathlib import Path
from typing import Any

from loguru import logger

from app.config import get_settings
from app.models.tables import Report


def export_markdown(report: Report) -> Path:
    """导出为 Markdown 文件。"""
    settings = get_settings()
    filename = f"report_{report.task_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
    out_path = settings.exports_abs / filename
    out_path.write_text(report.markdown_content, encoding="utf-8")
    logger.info(f"导出 Markdown: {out_path}")
    return out_path


def export_json(report: Report) -> Path:
    """导出为 JSON 文件。"""
    import json

    settings = get_settings()
    filename = f"report_{report.task_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    out_path = settings.exports_abs / filename
    out_path.write_text(
        json.dumps(report.full_json, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    logger.info(f"导出 JSON: {out_path}")
    return out_path


def export_to_pdf(report: Report) -> Path:
    """导出为 PDF 文件。

    使用 reportlab 生成中文 PDF（无需系统级依赖）。
    """
    import re

    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import (
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        PageBreak,
    )
    from reportlab.platypus.flowables import HRFlowable

    settings = get_settings()
    out_path = settings.exports_abs / f"report_{report.task_id}.pdf"

    # 注册中文字体（使用系统自带字体）
    font_name = "Helvetica"
    cn_font_path = _find_chinese_font()
    if cn_font_path:
        try:
            pdfmetrics.registerFont(TTFont("CN", cn_font_path))
            font_name = "CN"
            logger.info(f"注册中文字体: {cn_font_path}")
        except Exception as e:
            logger.warning(f"注册中文字体失败，回退 Helvetica: {e}")

    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        rightMargin=2 * cm,
        leftMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
    )

    # 样式
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ChnTitle",
        parent=styles["Title"],
        fontName=font_name,
        fontSize=18,
        leading=24,
        spaceAfter=12,
    )
    heading_style = ParagraphStyle(
        "ChnHeading",
        parent=styles["Heading2"],
        fontName=font_name,
        fontSize=14,
        leading=20,
        spaceBefore=12,
        spaceAfter=6,
        textColor="#1a56a8",
    )
    body_style = ParagraphStyle(
        "ChnBody",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=10,
        leading=16,
        spaceAfter=6,
    )

    story = []
    md = report.markdown_content

    # 简单 Markdown 解析
    lines = md.split("\n")
    for line in lines:
        stripped = line.strip()
        if not stripped:
            story.append(Spacer(1, 6))
            continue

        # 转义 XML 特殊字符
        safe = _escape_xml(stripped)

        if stripped.startswith("# "):
            story.append(Paragraph(safe[2:], title_style))
            story.append(HRFlowable(width="100%", thickness=1, color="#1a56a8"))
            story.append(Spacer(1, 12))
        elif stripped.startswith("## "):
            story.append(Paragraph(safe[3:], heading_style))
        elif stripped.startswith("> "):
            quote_style = ParagraphStyle(
                "Quote", parent=body_style, textColor="#666666", leftIndent=20
            )
            story.append(Paragraph(safe[2:], quote_style))
        elif stripped.startswith("- ") or stripped.startswith("* "):
            bullet_style = ParagraphStyle(
                "Bullet", parent=body_style, leftIndent=20, bulletIndent=10
            )
            story.append(Paragraph(f"• {safe[2:]}", bullet_style))
        else:
            story.append(Paragraph(safe, body_style))

    doc.build(story)
    logger.info(f"导出 PDF: {out_path}")
    return out_path


def _escape_xml(text: str) -> str:
    """转义 XML 特殊字符。"""
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _find_chinese_font() -> str | None:
    """查找系统可用的中文字体。"""
    # Windows 常见中文字体
    candidates = [
        "C:/Windows/Fonts/msyh.ttc",      # 微软雅黑
        "C:/Windows/Fonts/simsun.ttc",    # 宋体
        "C:/Windows/Fonts/simhei.ttf",    # 黑体
        "C:/Windows/Fonts/Deng.ttf",       # 等线
        "/System/Library/Fonts/PingFang.ttc",  # macOS
        "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",  # Linux
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    ]
    for path in candidates:
        if Path(path).exists():
            return path
    return None
