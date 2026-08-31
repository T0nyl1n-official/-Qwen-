"""认证路由：注册 / 登录 / 当前用户。

- 注册：用户名≥3字符、密码≥6位、确认密码一致；新用户默认非管理员
- 登录：校验用户名密码，签发 JWT
- /me：返回当前登录用户
认证接口均受令牌桶（按 IP）限流保护，防暴力破解。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.limiter import auth_bucket_state, check_auth_rate_limit
from app.models.db import get_db
from app.models.tables import User
from app.schemas.auth import LoginIn, LoginOut, RegisterIn, UserOut
from app.services.security import (
    create_access_token,
    get_current_user,
    hash_password,
    verify_password,
)

router = APIRouter()


@router.post(
    "/register",
    response_model=LoginOut,
    dependencies=[Depends(check_auth_rate_limit)],
)
async def register(payload: RegisterIn, db: Session = Depends(get_db)):
    """注册新用户（默认非管理员角色）。

    服务端二次校验：用户名>=3字符 / 密码>=6字符 / 确认密码一致（Pydantic 校验）。
    """
    username = payload.username.strip()

    exists = db.execute(
        select(User).where(User.username == username)
    ).scalar_one_or_none()
    if exists is not None:
        raise HTTPException(status_code=409, detail="用户名已存在")

    user = User(
        username=username,
        display_name=username,
        role="user",  # 注册用户一律为非管理员
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user)
    return LoginOut(access_token=token, user=UserOut.model_validate(user))


@router.post(
    "/login",
    response_model=LoginOut,
    dependencies=[Depends(check_auth_rate_limit)],
)
async def login(payload: LoginIn, db: Session = Depends(get_db)):
    """登录：校验用户名密码，签发 JWT 访问令牌。"""
    stmt = select(User).where(User.username == payload.username.strip())
    user = db.execute(stmt).scalar_one_or_none()

    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="用户名或密码错误")

    token = create_access_token(user)
    return LoginOut(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)):
    """返回当前登录用户信息。"""
    return user


@router.get("/rate-limit", tags=["限流"])
async def rate_limit_state(request: Request):
    """返回当前 IP 的认证限流桶状态（演示/监控用）。"""
    return auth_bucket_state(request)
