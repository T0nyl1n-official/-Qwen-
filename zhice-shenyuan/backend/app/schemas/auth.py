"""认证相关 Pydantic Schema。"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class RegisterIn(BaseModel):
    """注册请求（含确认密码，服务端二次校验）。"""

    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)
    confirm_password: str = Field(..., min_length=1, max_length=128)

    @field_validator("username")
    @classmethod
    def _check_username(cls, v: str) -> str:
        # 用户名至少三个字符
        if len(v.strip()) < 3:
            raise ValueError("用户名需至少三个字符")
        return v.strip()

    @field_validator("password")
    @classmethod
    def _check_password(cls, v: str) -> str:
        # 密码至少六位
        if len(v) < 6:
            raise ValueError("密码需至少六位")
        return v

    @field_validator("confirm_password")
    @classmethod
    def _check_confirm(cls, v: str, info) -> str:
        password = info.data.get("password")
        if password is not None and v != password:
            raise ValueError("两次输入的密码不一致")
        return v


class LoginIn(BaseModel):
    """登录请求。"""

    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)


class UserOut(BaseModel):
    """用户信息（不含密码哈希）。"""

    id: str
    username: str
    display_name: str | None = None
    role: str
    created_at: datetime

    model_config = {"from_attributes": True}


class LoginOut(BaseModel):
    """登录/注册成功返回（JWT + 用户信息）。"""

    access_token: str
    token_type: str = "bearer"
    user: UserOut
