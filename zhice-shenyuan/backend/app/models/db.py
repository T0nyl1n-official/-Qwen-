"""数据库引擎与会话管理。

使用 SQLite（原型期）/ PostgreSQL（进阶）。
通过 SQLAlchemy 2.0 ORM 提供数据访问。
"""

from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


_settings = get_settings()


# ===== 引擎创建 =====
# SQLite 需要启用外键约束
connect_args: dict[str, Any] = {}
if _settings.database_url.startswith("sqlite"):
    connect_args = {"check_same_thread": False}

engine: Engine = create_engine(
    _settings.database_url,
    echo=False,
    connect_args=connect_args,
    future=True,
)


@event.listens_for(Engine, "connect")
def _set_sqlite_pragma(dbapi_conn: Any, _conn_record: Any) -> None:
    """SQLite 启用外键约束与 WAL 模式。"""
    if _settings.database_url.startswith("sqlite"):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.execute("PRAGMA journal_mode=WAL;")
        cur.close()


SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    class_=Session,
    future=True,
)


class Base(DeclarativeBase):
    """ORM 基类。"""


def init_db() -> None:
    """创建所有数据表。"""
    # 触发表模型注册
    from app.models import tables  # noqa: F401

    Base.metadata.create_all(bind=engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI 依赖：提供数据库会话并自动关闭。"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def db_session() -> Generator[Session, None, None]:
    """同步代码上下文：提供数据库会话并自动提交/回滚/关闭。"""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
