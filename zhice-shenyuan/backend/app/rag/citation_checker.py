"""引用校验模块。

确保假设中的参考文献来自真实来源，禁止虚构引用。

校验逻辑：
1. 每条引用必须匹配一个已上传文件或文献分块
2. DOI 格式校验（如果提供）
3. 标题模糊匹配已有文献
4. 未匹配的引用标记为"可疑"
"""

import re
from dataclasses import dataclass, field
from typing import Any

from loguru import logger
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.tables import DocumentChunk, FileRecord


# DOI 正则（简化版）
DOI_PATTERN = re.compile(r"^10\.\d{4,9}/[-._;()/:a-zA-Z0-9]+$")


@dataclass
class CitationCheckResult:
    """引用校验结果。"""

    total: int = 0
    verified: int = 0
    suspicious: int = 0
    details: list[dict[str, Any]] = field(default_factory=list)
    # details 中每条: {title, authors, year, doi, status, matched_file, match_method, score}


def check_citations(
    references: list[dict[str, Any]],
    db: Session,
    project_id: str | None = None,
) -> CitationCheckResult:
    """校验假设中的参考文献是否来自真实来源。

    Args:
        references: 假设中的参考文献列表
        db: 数据库会话
        project_id: 项目 ID（用于限定检索范围）

    Returns:
        CitationCheckResult 校验结果
    """
    result = CitationCheckResult(total=len(references or []))

    if not references:
        return result

    # 加载所有已上传文件（文献类）
    stmt = select(FileRecord).where(FileRecord.file_type.in_(["pdf", "text"]))
    if project_id:
        stmt = stmt.where(FileRecord.project_id == project_id)
    files = db.execute(stmt).scalars().all()

    # 加载所有文献分块
    chunk_stmt = select(DocumentChunk)
    if project_id:
        chunk_stmt = chunk_stmt.join(FileRecord).where(
            FileRecord.project_id == project_id
        )
    chunks = db.execute(chunk_stmt).scalars().all()

    for ref in references:
        if not isinstance(ref, dict):
            continue

        detail = _check_single_reference(ref, files, chunks)
        result.details.append(detail)

        if detail["status"] == "verified":
            result.verified += 1
        else:
            result.suspicious += 1

    logger.info(
        f"引用校验完成: 总计 {result.total}, "
        f"已验证 {result.verified}, 可疑 {result.suspicious}"
    )
    return result


def _check_single_reference(
    ref: dict[str, Any],
    files: list[FileRecord],
    chunks: list[DocumentChunk],
) -> dict[str, Any]:
    """校验单条引用。

    匹配策略（按优先级）：
    1. DOI 精确匹配
    2. 标题精确匹配
    3. 标题模糊匹配（包含关系）
    4. 作者 + 年份匹配
    """
    title = (ref.get("title") or "").strip()
    authors = ref.get("authors", [])
    year = ref.get("year")
    doi = (ref.get("doi") or "").strip()

    detail: dict[str, Any] = {
        "title": title,
        "authors": authors,
        "year": year,
        "doi": doi,
        "status": "suspicious",
        "matched_file": None,
        "match_method": None,
        "score": 0.0,
    }

    # 策略 1：DOI 匹配
    if doi:
        if not DOI_PATTERN.match(doi):
            detail["score"] = -1.0
            detail["match_method"] = "doi_format_error"
            return detail

        # 在文件元数据中搜索 DOI
        for f in files:
            meta = f.metadata_json or {}
            if isinstance(meta, dict):
                ref_list = meta.get("references", [])
                for r in ref_list:
                    if isinstance(r, dict) and r.get("doi", "").strip() == doi:
                        detail["status"] = "verified"
                        detail["matched_file"] = f.filename
                        detail["match_method"] = "doi_exact"
                        detail["score"] = 1.0
                        return detail

    # 策略 2：标题精确匹配
    if title:
        title_lower = title.lower()
        for f in files:
            if f.filename.lower().replace(".pdf", "") == title_lower:
                detail["status"] = "verified"
                detail["matched_file"] = f.filename
                detail["match_method"] = "title_exact_filename"
                detail["score"] = 0.95
                return detail

        # 在文件元数据中搜索标题
        for f in files:
            meta = f.metadata_json or {}
            if isinstance(meta, dict):
                ref_list = meta.get("references", [])
                for r in ref_list:
                    if isinstance(r, dict):
                        ref_title = (r.get("title") or "").strip().lower()
                        if ref_title and ref_title == title_lower:
                            detail["status"] = "verified"
                            detail["matched_file"] = f.filename
                            detail["match_method"] = "title_exact_metadata"
                            detail["score"] = 0.9
                            return detail

    # 策略 3：标题模糊匹配（包含关系）
    if title and len(title) > 10:
        title_lower = title.lower()
        for f in files:
            meta = f.metadata_json or {}
            if isinstance(meta, dict):
                ref_list = meta.get("references", [])
                for r in ref_list:
                    if isinstance(r, dict):
                        ref_title = (r.get("title") or "").strip().lower()
                        if ref_title and (
                            title_lower in ref_title or ref_title in title_lower
                        ):
                            detail["status"] = "verified"
                            detail["matched_file"] = f.filename
                            detail["match_method"] = "title_fuzzy"
                            detail["score"] = 0.75
                            return detail

    # 策略 4：在文献分块中搜索标题关键词
    if title:
        # 提取标题中的关键词
        keywords = [w for w in title.split() if len(w) > 3]
        if keywords:
            for chunk in chunks:
                content_lower = chunk.content.lower()
                matched_kw = sum(1 for kw in keywords if kw.lower() in content_lower)
                if matched_kw >= max(2, len(keywords) // 2):
                    detail["status"] = "verified"
                    detail["matched_file"] = chunk.section or "文献分块"
                    detail["match_method"] = "chunk_keyword_match"
                    detail["score"] = 0.6
                    return detail

    # 策略 5：作者 + 年份匹配
    if authors and year:
        author_str = " ".join(authors) if isinstance(authors, list) else str(authors)
        for f in files:
            meta = f.metadata_json or {}
            if isinstance(meta, dict):
                ref_list = meta.get("references", [])
                for r in ref_list:
                    if isinstance(r, dict):
                        ref_authors = r.get("authors", [])
                        ref_year = r.get("year")
                        if (
                            ref_year == year
                            and ref_authors
                            and _authors_overlap(authors, ref_authors)
                        ):
                            detail["status"] = "verified"
                            detail["matched_file"] = f.filename
                            detail["match_method"] = "author_year_match"
                            detail["score"] = 0.7
                            return detail

    # 未匹配
    detail["match_method"] = "no_match"
    return detail


def _authors_overlap(authors1: list[str], authors2: list[str]) -> bool:
    """检查两组作者是否有重叠（至少一个姓氏匹配）。"""
    if not authors1 or not authors2:
        return False

    # 提取姓氏（最后一个词）
    surnames1 = {a.split()[-1].lower() for a in authors1 if a.strip()}
    surnames2 = {a.split()[-1].lower() for a in authors2 if a.strip()}

    return bool(surnames1 & surnames2)


def format_citation_report(result: CitationCheckResult) -> str:
    """格式化引用校验报告（用于日志和展示）。"""
    lines = [
        f"引用校验报告",
        f"  总计: {result.total}",
        f"  已验证: {result.verified}",
        f"  可疑: {result.suspicious}",
        "",
    ]
    for d in result.details:
        status_icon = "OK" if d["status"] == "verified" else "!!"
        lines.append(
            f"  [{status_icon}] {d['title'][:60]}... | "
            f"method={d['match_method']} | score={d['score']:.2f}"
        )
    return "\n".join(lines)
