"""认证与授权工具：密码哈希 + JWT 签发/校验 + FastAPI 依赖注入。

安全范式：
- 密码使用 PBKDF2-SHA256（120k 迭代 + 随机盐），纯标准库实现，无额外依赖
- 登录态使用 JWT（PyJWT），默认 HS256，24 小时过期
- 依赖注入：
  - get_current_user: 校验 Bearer Token，返回当前用户（未登录 401）
  - require_admin: 在当前用户基础上校验管理员角色（非管理员 403）
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.db import get_db
from app.models.tables import User

# PBKDF2 迭代次数（OWASP 推荐 >= 600k；120k 为演示与性能折中）
_PBKDF2_ITERATIONS = 120_000


def hash_password(password: str) -> str:
    """使用 PBKDF2-SHA256 生成带随机盐的密码哈希。"""
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt),
        _PBKDF2_ITERATIONS,
    )
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(password: str, hashed: str | None) -> bool:
    """校验密码是否与哈希匹配（使用恒定时间比较防时序攻击）。"""
    if not hashed:
        return False
    try:
        algo, salt, hexdigest = hashed.split("$", 2)
        if algo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt),
            _PBKDF2_ITERATIONS,
        )
        return secrets.compare_digest(dk.hex(), hexdigest)
    except Exception:
        return False


def create_access_token(user: User) -> str:
    """为用户签发 JWT 访问令牌（含角色声明）。"""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user.id,
        "username": user.username,
        "role": user.role,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_expire_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    """解码并校验 JWT（非法/过期会抛出 jwt.PyJWTError）。"""
    settings = get_settings()
    return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])


_bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """校验 Bearer Token 并返回当前用户（未登录 / 无效 / 过期 -> 401）。"""
    if credentials is None:
        raise HTTPException(status_code=401, detail="未登录或登录已过期")
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="登录凭证无效或已过期")
    user_id = payload.get("sub")
    user = db.get(User, user_id) if user_id else None
    if user is None:
        raise HTTPException(status_code=401, detail="用户不存在或已被删除")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    """管理员权限守卫：非管理员返回 403。"""
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="需要管理员权限")
    return user
