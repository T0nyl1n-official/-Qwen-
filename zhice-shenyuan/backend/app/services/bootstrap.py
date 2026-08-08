"""演示数据初始化。

应用启动时确保存在默认用户与演示项目，便于前端直接联调。
"""

from loguru import logger
from sqlalchemy import select

from app.models.db import db_session
from app.models.tables import Project, User


DEMO_USER_USERNAME = "demo"
DEMO_USER_ID = "demo"  # 固定 ID，便于前端直接用 username 作为 user_id 查询
DEMO_USER_DISPLAY = "演示用户"
DEMO_PROJECT_NAME = "深层碳酸盐岩储层甜点区预测（演示项目）"


def ensure_demo_data() -> None:
    """确保存在默认演示用户与项目。"""
    with db_session() as db:
        # 检查默认用户
        stmt = select(User).where(User.username == DEMO_USER_USERNAME)
        user = db.execute(stmt).scalar_one_or_none()

        if user is None:
            user = User(
                id=DEMO_USER_ID,
                username=DEMO_USER_USERNAME,
                display_name=DEMO_USER_DISPLAY,
            )
            db.add(user)
            db.flush()
            logger.info(f"创建默认演示用户: {DEMO_USER_USERNAME} (id={user.id})")
        else:
            logger.debug(f"默认演示用户已存在: {user.id}")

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
