"""报告路由。"""

import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.db import get_db
from app.models.tables import Hypothesis, Report
from app.schemas.report import ReportOut

router = APIRouter()


@router.get("/{task_id}/report", response_model=ReportOut)
async def get_report(task_id: str, db: Session = Depends(get_db)):
    """返回任务的最终研究报告。"""
    stmt = select(Report).where(Report.task_id == task_id)
    report = db.execute(stmt).scalar_one_or_none()
    if report is None:
        raise HTTPException(status_code=404, detail="暂无报告")
    return report


@router.get("/{task_id}/export")
async def export_report(
    task_id: str,
    format: str = "markdown",
    db: Session = Depends(get_db),
):
    """导出报告。

    Args:
        format: markdown / pdf / json
    """
    stmt = select(Report).where(Report.task_id == task_id)
    report = db.execute(stmt).scalar_one_or_none()
    if report is None:
        raise HTTPException(status_code=404, detail="暂无报告，无法导出")

    settings = get_settings()

    if format == "markdown":
        content = report.markdown_content
        filename = f"report_{task_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
        return Response(
            content=content,
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    elif format == "json":
        content = json.dumps(
            report.full_json, ensure_ascii=False, indent=2
        )
        filename = f"report_{task_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        return Response(
            content=content,
            media_type="application/json; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    elif format == "pdf":
        # PDF 导出（通过 reportlab 转换）
        from app.services.exporter import export_to_pdf

        try:
            pdf_path = export_to_pdf(report)
            return FileResponse(
                path=str(pdf_path),
                media_type="application/pdf",
                filename=f"report_{task_id}.pdf",
            )
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"PDF 导出失败: {e}")

    else:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的格式: {format}，可选: markdown / pdf / json",
        )
