"""文件解析分发服务。

根据文件类型调用对应的解析器（PDF / CSV / 图像 / 文本），
并保存解析结果到存储目录，更新 FileRecord 状态。
"""

import json
from pathlib import Path
from typing import Any

from loguru import logger
from sqlalchemy.orm import Session

from app.models.tables import FileRecord, FileType
from app.parsers import parse_csv, parse_image, parse_pdf, parse_text
from app.storage.local import get_storage


def detect_file_type(filename: str, mime_type: str | None = None) -> str:
    """根据文件名与 MIME 推断文件类型。"""
    suffix = Path(filename).suffix.lower()
    type_map = {
        ".pdf": FileType.PDF.value,
        ".csv": FileType.CSV.value,
        ".xlsx": FileType.EXCEL.value,
        ".xls": FileType.EXCEL.value,
        ".png": FileType.IMAGE.value,
        ".jpg": FileType.IMAGE.value,
        ".jpeg": FileType.IMAGE.value,
        ".tif": FileType.IMAGE.value,
        ".tiff": FileType.IMAGE.value,
        ".svg": FileType.IMAGE.value,
        ".txt": FileType.TEXT.value,
        ".md": FileType.TEXT.value,
        ".segy": FileType.SEG_Y.value,
        ".sgy": FileType.SEG_Y.value,
    }
    return type_map.get(suffix, FileType.OTHER.value)


async def parse_file(file_record: FileRecord, db: Session) -> dict[str, Any]:
    """解析单个文件，更新 file_record，返回解析结果。

    Args:
        file_record: 文件记录（含 stored_path）
        db: 数据库会话

    Returns:
        解析结果字典
    """
    file_path = Path(file_record.stored_path)
    logger.info(f"开始解析文件: {file_record.filename} (类型={file_record.file_type})")

    result: dict[str, Any] = {}
    parsed_suffix = ".json"

    try:
        if file_record.file_type == FileType.PDF.value:
            result = parse_pdf(file_path)
            parsed_suffix = ".json"

        elif file_record.file_type in (FileType.CSV.value, FileType.EXCEL.value):
            result = parse_csv(file_path)
            parsed_suffix = ".json"

        elif file_record.file_type == FileType.IMAGE.value:
            result = await parse_image(file_path, use_vision_model=True)
            parsed_suffix = ".json"

        elif file_record.file_type == FileType.TEXT.value:
            result = parse_text(file_path)
            parsed_suffix = ".json"

        elif file_record.file_type == FileType.SEG_Y.value:
            result = {
                "note": "SEG-Y 文件元数据说明",
                "file_name": file_record.filename,
            }
            # SEG-Y 实际解析需 obspy / segyio，原型期仅记录元信息
            parsed_suffix = ".json"

        else:
            result = {"note": f"暂不支持的文件类型: {file_record.file_type}"}

        # 保存解析结果
        storage = get_storage()
        parsed_path = storage.save_parsed(
            file_id=file_record.id,
            suffix=parsed_suffix,
            content=json.dumps(result, ensure_ascii=False, indent=2),
        )

        # 更新 file_record
        file_record.parsed = True
        file_record.parsed_path = str(parsed_path)
        file_record.metadata_json = {
            "parse_status": "success",
            "result_keys": list(result.keys()) if isinstance(result, dict) else [],
        }
        db.add(file_record)
        db.commit()

        logger.info(
            f"文件解析成功: {file_record.filename} | 结果键={list(result.keys()) if isinstance(result, dict) else 'N/A'}"
        )
        return result

    except Exception as e:
        logger.exception(f"文件解析失败: {file_record.filename} | {e}")
        file_record.parsed = False
        file_record.metadata_json = {
            "parse_status": "failed",
            "error": str(e),
        }
        db.add(file_record)
        db.commit()
        raise


def load_parsed_result(file_record: FileRecord) -> dict[str, Any] | None:
    """加载已保存的解析结果。"""
    if not file_record.parsed or not file_record.parsed_path:
        return None
    parsed_path = Path(file_record.parsed_path)
    if not parsed_path.exists():
        return None
    try:
        return json.loads(parsed_path.read_text(encoding="utf-8"))
    except Exception as e:
        logger.warning(f"加载解析结果失败: {e}")
        return None
