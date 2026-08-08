"""文件上传与查询路由。"""

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.projects import ProjectOut
from app.models.db import get_db
from app.models.tables import FileRecord, FileType
from app.schemas.file import FileOut, FileUploadOut
from app.services.file_parser import detect_file_type
from app.storage.local import get_storage

router = APIRouter()

# 允许的文件类型
ALLOWED_SUFFIXES = {
    ".pdf", ".csv", ".xlsx", ".xls",
    ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".svg",
    ".txt", ".md",
    ".segy", ".sgy",
}
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB


@router.post("/upload", response_model=FileUploadOut)
async def upload_file(
    project_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    """上传文件到指定项目。"""
    # 校验文件名与大小
    if not file.filename:
        raise HTTPException(status_code=400, detail="文件名为空")

    suffix = Path(file.filename).suffix.lower()
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的文件类型: {suffix}，允许: {', '.join(ALLOWED_SUFFIXES)}",
        )

    content = await file.read()
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=400,
            detail=f"文件过大: {len(content)} bytes，最大 {MAX_FILE_SIZE} bytes",
        )

    # 保存文件
    storage = get_storage()
    stored_path = storage.save_upload(project_id, file.filename, content)

    # 推断文件类型
    file_type = detect_file_type(file.filename, file.content_type)

    # 写入数据库
    record = FileRecord(
        project_id=project_id,
        filename=file.filename,
        stored_path=str(stored_path),
        file_type=file_type,
        size=len(content),
        mime_type=file.content_type,
        metadata_json={"original_name": file.filename},
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return FileUploadOut(
        file_id=record.id,
        filename=record.filename,
        file_type=record.file_type,
        size=record.size,
        mime_type=record.mime_type,
    )


@router.get("/{file_id}", response_model=FileOut)
async def get_file(file_id: str, db: Session = Depends(get_db)):
    """获取文件详情。"""
    record = db.get(FileRecord, file_id)
    if record is None:
        raise HTTPException(status_code=404, detail="文件不存在")
    return record


@router.get("", response_model=list[FileOut])
async def list_files(project_id: str, db: Session = Depends(get_db)):
    """列出项目的所有文件。"""
    stmt = (
        select(FileRecord)
        .where(FileRecord.project_id == project_id)
        .order_by(FileRecord.created_at.desc())
    )
    return db.execute(stmt).scalars().all()


@router.get("/{file_id}/parsed")
async def get_parsed_result(file_id: str, db: Session = Depends(get_db)):
    """获取文件的解析结果。"""
    from app.services.file_parser import load_parsed_result

    record = db.get(FileRecord, file_id)
    if record is None:
        raise HTTPException(status_code=404, detail="文件不存在")

    result = load_parsed_result(record)
    if result is None:
        raise HTTPException(status_code=404, detail="文件尚未解析或解析结果丢失")
    return result


@router.get("/{file_id}/download")
async def download_file(file_id: str, db: Session = Depends(get_db)):
    """下载原始文件。"""
    record = db.get(FileRecord, file_id)
    if record is None:
        raise HTTPException(status_code=404, detail="文件不存在")
    path = Path(record.stored_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail="文件已被删除")
    return FileResponse(
        path=str(path),
        filename=record.filename,
        media_type=record.mime_type or "application/octet-stream",
    )


@router.delete("/{file_id}")
async def delete_file(file_id: str, db: Session = Depends(get_db)):
    """删除文件。"""
    record = db.get(FileRecord, file_id)
    if record is None:
        raise HTTPException(status_code=404, detail="文件不存在")
    # 删除物理文件
    path = Path(record.stored_path)
    if path.exists():
        path.unlink()
    db.delete(record)
    db.commit()
    return {"detail": "已删除", "file_id": file_id}


@router.post("/{file_id}/reparse")
async def reparse_file(file_id: str, db: Session = Depends(get_db)):
    """重新解析文件（解析失败或需要更新时使用）。"""
    record = db.get(FileRecord, file_id)
    if record is None:
        raise HTTPException(status_code=404, detail="文件不存在")

    from app.services.file_parser import parse_file

    try:
        result = await parse_file(record, db)
        return {
            "detail": "重新解析成功",
            "file_id": file_id,
            "file_type": record.file_type,
            "result": result,
        }
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"重新解析失败: {e}"
        )
