"""项目路由。"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.db import get_db
from app.models.tables import Project, User

router = APIRouter()


class ProjectCreateIn(BaseModel):
    user_id: str
    name: str = Field(..., min_length=1, max_length=256)
    description: str | None = None


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    name: str
    description: str | None = None
    created_at: Any


@router.get("", response_model=list[ProjectOut])
async def list_projects(user_id: str | None = None, db: Session = Depends(get_db)):
    """查询项目列表。"""
    stmt = select(Project)
    if user_id:
        stmt = stmt.where(Project.user_id == user_id)
    stmt = stmt.order_by(Project.created_at.desc())
    return db.execute(stmt).scalars().all()


@router.post("", response_model=ProjectOut)
async def create_project(payload: ProjectCreateIn, db: Session = Depends(get_db)):
    """创建项目。"""
    # 校验用户存在
    user = db.get(User, payload.user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="用户不存在")

    project = Project(
        user_id=payload.user_id,
        name=payload.name,
        description=payload.description,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


@router.get("/{project_id}", response_model=ProjectOut)
async def get_project(project_id: str, db: Session = Depends(get_db)):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    return project


class ProjectUpdateIn(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=256)
    description: str | None = None


@router.put("/{project_id}", response_model=ProjectOut)
async def update_project(
    project_id: str, payload: ProjectUpdateIn, db: Session = Depends(get_db)
):
    """更新项目信息。"""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    if payload.name is not None:
        project.name = payload.name
    if payload.description is not None:
        project.description = payload.description
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


@router.delete("/{project_id}")
async def delete_project(project_id: str, db: Session = Depends(get_db)):
    """删除项目及其关联数据（级联删除文件、任务等）。"""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="项目不存在")

    # 级联删除关联数据
    from app.models.tables import AgentRun, Evidence, FileRecord, Hypothesis, Report, Task

    # 查询关联任务
    tasks = db.execute(
        select(Task).where(Task.project_id == project_id)
    ).scalars().all()
    for task in tasks:
        # 删除任务的关联数据
        db.execute(
            select(AgentRun).where(AgentRun.task_id == task.id)
        ).scalars().all()
        db.query(AgentRun).filter(AgentRun.task_id == task.id).delete()
        db.query(Evidence).filter(Evidence.task_id == task.id).delete()
        db.query(Hypothesis).filter(Hypothesis.task_id == task.id).delete()
        db.query(Report).filter(Report.task_id == task.id).delete()

    db.query(Task).filter(Task.project_id == project_id).delete()
    db.query(FileRecord).filter(FileRecord.project_id == project_id).delete()
    db.delete(project)
    db.commit()
    return {"detail": "项目已删除", "project_id": project_id}


@router.get("/users/{user_id}/default")
async def get_or_create_default_project(user_id: str, db: Session = Depends(get_db)):
    """获取或创建用户的默认演示项目。"""
    from app.services.bootstrap import DEMO_PROJECT_NAME

    stmt = select(Project).where(
        Project.user_id == user_id,
        Project.name == DEMO_PROJECT_NAME,
    )
    project = db.execute(stmt).scalar_one_or_none()
    if project is None:
        project = Project(
            user_id=user_id,
            name=DEMO_PROJECT_NAME,
            description="深层碳酸盐岩储层甜点区预测演示项目",
        )
        db.add(project)
        db.commit()
        db.refresh(project)
    return {"project_id": project.id, "name": project.name}
