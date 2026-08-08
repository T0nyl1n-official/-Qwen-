"""本地文件存储。

原型期使用本地目录保存上传文件与解析结果。
进阶可替换为 MinIO / S3 实现。
"""

from pathlib import Path

from app.config import get_settings


class LocalStorage:
    """本地文件系统存储。"""

    def __init__(self) -> None:
        self._settings = get_settings()
        self._settings.ensure_dirs()

    @property
    def upload_root(self) -> Path:
        return self._settings.storage_abs

    @property
    def parsed_root(self) -> Path:
        return self._settings.parsed_abs

    def save_upload(self, project_id: str, filename: str, content: bytes) -> Path:
        """保存上传文件，按项目隔离目录。"""
        project_dir = self.upload_root / project_id
        project_dir.mkdir(parents=True, exist_ok=True)
        # 避免文件名冲突：用时间戳前缀
        from datetime import datetime

        ts = datetime.now().strftime("%Y%m%d_%H%M%S_")
        safe_name = ts + Path(filename).name
        file_path = project_dir / safe_name
        file_path.write_bytes(content)
        return file_path

    def save_parsed(self, file_id: str, suffix: str, content: str | bytes) -> Path:
        """保存解析结果。"""
        parsed_dir = self.parsed_root / file_id
        parsed_dir.mkdir(parents=True, exist_ok=True)
        file_path = parsed_dir / f"parsed{suffix}"
        if isinstance(content, str):
            file_path.write_text(content, encoding="utf-8")
        else:
            file_path.write_bytes(content)
        return file_path

    def get_upload(self, project_id: str, stored_name: str) -> Path:
        return self.upload_root / project_id / stored_name

    def read_upload(self, project_id: str, stored_name: str) -> bytes:
        return self.get_upload(project_id, stored_name).read_bytes()


# 单例
_storage: LocalStorage | None = None


def get_storage() -> LocalStorage:
    """获取存储实例（单例）。"""
    global _storage
    if _storage is None:
        _storage = LocalStorage()
    return _storage
