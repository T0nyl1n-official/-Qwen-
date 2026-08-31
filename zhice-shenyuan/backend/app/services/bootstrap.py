"""演示数据初始化。

应用启动时确保存在默认用户与演示项目，便于前端直接联调。
同时创建 JWT 认证所需的初始账号：
- admin / 123456（管理员）
- testuser / 123456（非管理员）
"""

from loguru import logger
from sqlalchemy import select

from app.models.db import db_session
from app.models.tables import Project, User
from app.services.security import hash_password


DEMO_USER_USERNAME = "demo"
DEMO_USER_ID = "demo"  # 固定 ID，便于前端直接用 username 作为 user_id 查询
DEMO_USER_DISPLAY = "演示用户"
DEMO_PROJECT_NAME = "深层碳酸盐岩储层甜点区预测（演示项目）"

# 初始账号（JWT 认证）：admin=管理员，testuser=非管理员
INITIAL_ACCOUNTS = [
    {
        "username": "admin",
        "password": "123456",
        "role": "admin",
        "display_name": "系统管理员",
        "fixed_id": "admin",
    },
    {
        "username": "testuser",
        "password": "123456",
        "role": "user",
        "display_name": "测试用户",
        "fixed_id": "testuser",
    },
]
# 初始密码（demo 用户同样回填，便于原有演示流程继续使用）
DEFAULT_PASSWORD = "123456"


def _ensure_user(
    db,
    username: str,
    password: str,
    role: str,
    display_name: str | None = None,
    fixed_id: str | None = None,
) -> User:
    """确保用户存在且角色/密码正确（不存在则创建，缺哈希则回填）。"""
    stmt = select(User).where(User.username == username)
    user = db.execute(stmt).scalar_one_or_none()

    if user is None:
        user = User(
            id=fixed_id,
            username=username,
            display_name=display_name,
            role=role,
            password_hash=hash_password(password),
        )
        db.add(user)
        db.flush()
        logger.info(f"创建初始账号: {username} (角色={role})")
    else:
        # 历史用户回填：补角色与初始密码哈希（幂等，仅当缺失时）
        changed = False
        if not user.role:
            user.role = role
            changed = True
        if not user.password_hash:
            user.password_hash = hash_password(password)
            changed = True
        if changed:
            db.add(user)
            logger.info(f"回填初始账号: {username} (角色={role})")
    return user


def ensure_demo_data() -> None:
    """确保存在默认演示用户与项目，以及初始认证账号。"""
    with db_session() as db:
        # 初始认证账号（admin / testuser）
        for acc in INITIAL_ACCOUNTS:
            _ensure_user(
                db,
                username=acc["username"],
                password=acc["password"],
                role=acc["role"],
                display_name=acc["display_name"],
                fixed_id=acc["fixed_id"],
            )

        # 演示用户（前端原有流程使用 username='demo'）
        user = _ensure_user(
            db,
            username=DEMO_USER_USERNAME,
            password=DEFAULT_PASSWORD,
            role="user",
            display_name=DEMO_USER_DISPLAY,
            fixed_id=DEMO_USER_ID,
        )

        # 检查演示项目
        stmt = select(Project).where(
            Project.user_id == user.id,
            Project.name == DEMO_PROJECT_NAME,
        )
        project = db.execute(stmt).scalar_one_or_none()

        if project is None:
            project = Project(
                user_id=user.id,
                name=DEMO_PROJECT_NAME,
                description=(
                    "围绕某盆地深层碳酸盐岩储层，演示断裂-热液-溶蚀耦合假设生成与验证方案。"
                    "包含示例文献、测井数据、地震剖面图与盆地背景说明。"
                ),
            )
            db.add(project)
            db.flush()
            logger.info(f"创建演示项目: {DEMO_PROJECT_NAME} (id={project.id})")
        else:
            logger.debug(f"演示项目已存在: {project.id}")

        db.commit()

    return None
