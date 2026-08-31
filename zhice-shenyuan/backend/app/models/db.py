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
    """创建所有数据表，并执行轻量迁移。"""
    # 触发表模型注册
    from app.models import tables  # noqa: F401

    Base.metadata.create_all(bind=engine)
    _migrate_task_code()
    _migrate_quick_thinking()
    _migrate_auth()


def _migrate_task_code() -> None:
    """为已存在的 tasks 表补充 task_code 列并回填历史数据。

    create_all 不会给已存在的表新增列，因此这里手动执行
    ALTER TABLE ADD COLUMN，再按 created_at 顺序为历史任务回填
    形如 T-YYYYMMDD-XXXX 的专属编码。
    """
    with engine.begin() as conn:
        cols = [r[1] for r in conn.exec_driver_sql("PRAGMA table_info(tasks)").fetchall()]
        if "task_code" not in cols:
            conn.exec_driver_sql("ALTER TABLE tasks ADD COLUMN task_code VARCHAR(32)")
        # 回填：为缺少编码的历史任务按日期+序号赋值
        rows = conn.exec_driver_sql(
            "SELECT id, created_at FROM tasks WHERE task_code IS NULL ORDER BY created_at ASC"
        ).fetchall()
        if not rows:
            return
        # 分组统计每日期序号
        seq_by_date: dict[str, int] = {}
        for tid, created in rows:
            date = created[:10] if created else "unknown"
            seq_by_date[date] = seq_by_date.get(date, 0) + 1
            code = f"T-{date.replace('-', '')}-{seq_by_date[date]:04d}"
            conn.exec_driver_sql(
                "UPDATE tasks SET task_code = ? WHERE id = ?", (code, tid)
            )


def _migrate_quick_thinking() -> None:
    """为已存在的 quick_messages 表补充 thinking 列（模型思考过程）。

    create_all 不会给已存在的表新增列，因此这里手动执行
    ALTER TABLE ADD COLUMN。历史消息的 thinking 保持 NULL（视为无思考）。
    """
    with engine.begin() as conn:
        cols = [
            r[1]
            for r in conn.exec_driver_sql("PRAGMA table_info(quick_messages)").fetchall()
        ]
        if "thinking" not in cols:
            conn.exec_driver_sql(
                "ALTER TABLE quick_messages ADD COLUMN thinking TEXT"
            )


def _migrate_auth() -> None:
    """为已存在的 users 表补充 role / password_hash 列（JWT 认证）。

    create_all 不会给已存在的表新增列，因此这里手动执行
    ALTER TABLE ADD COLUMN。历史用户默认 role='user'、password_hash=NULL
    （密码由 bootstrap 统一回填为初始密码 123456）。
    """
    with engine.begin() as conn:
        cols = [r[1] for r in conn.exec_driver_sql("PRAGMA table_info(users)").fetchall()]
        if "role" not in cols:
            conn.exec_driver_sql(
                "ALTER TABLE users ADD COLUMN role VARCHAR(16) DEFAULT 'user'"
            )
        if "password_hash" not in cols:
            conn.exec_driver_sql(
                "ALTER TABLE users ADD COLUMN password_hash TEXT"
            )


def next_task_code(db: Session) -> str:
    """生成下一个任务专属编码 T-YYYYMMDD-XXXX（按当天创建顺序递增）。"""
    from datetime import datetime, timezone
    from sqlalchemy import func

    from app.models.tables import Task

    today = datetime.now(timezone.utc).date().strftime("%Y%m%d")
    count = (
        db.query(func.count(Task.id))
        .filter(Task.task_code.like(f"T-{today}-%"))
        .scalar()
        or 0
    )
    return f"T-{today}-{count + 1:04d}"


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
