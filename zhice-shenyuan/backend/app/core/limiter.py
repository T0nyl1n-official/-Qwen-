"""令牌桶限流（准入控制）。

设计目标：
- 防穿透（穿透）：单个来源高频打满服务 → 按 IP 限流，认证接口防暴力破解
- 防雪崩（雪崩）：突发洪峰击穿下游 → 全局令牌桶做准入控制，超限即 429

实现：
- TokenBucket: 线程安全的令牌桶（容量 + 每秒补充速率）
- TokenBucketMiddleware: 全局 API 准入中间件（排除健康检查）
- check_auth_rate_limit: 认证接口按 IP 的独立限流依赖
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict
from typing import Any

from fastapi import HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.config import get_settings


class TokenBucket:
    """线程安全的令牌桶。"""

    def __init__(self, capacity: float, refill_per_sec: float) -> None:
        self.capacity = float(capacity)
        self.refill = float(refill_per_sec)
        self._tokens = float(capacity)
        self._last = time.monotonic()
        self._lock = threading.Lock()

    def try_consume(self, tokens: float = 1.0) -> bool:
        """尝试消费 tokens 个令牌，不足返回 False（不阻塞）。"""
        with self._lock:
            now = time.monotonic()
            self._tokens = min(self.capacity, self._tokens + (now - self._last) * self.refill)
            self._last = now
            if self._tokens >= tokens:
                self._tokens -= tokens
                return True
            return False

    @property
    def available(self) -> float:
        """当前可用令牌数（用于状态展示）。"""
        with self._lock:
            now = time.monotonic()
            return min(self.capacity, self._tokens + (now - self._last) * self.refill)


# ===== 全局准入令牌桶 =====
_global_bucket: TokenBucket | None = None
_global_bucket_lock = threading.Lock()


def get_global_bucket() -> TokenBucket:
    """获取全局准入令牌桶单例（按配置参数懒创建）。"""
    global _global_bucket
    with _global_bucket_lock:
        if _global_bucket is None:
            s = get_settings()
            _global_bucket = TokenBucket(
                capacity=s.ratelimit_global_capacity,
                refill_per_sec=s.ratelimit_global_refill,
            )
        return _global_bucket


def reset_global_bucket() -> TokenBucket:
    """重置全局令牌桶（配置变更后调用）。"""
    global _global_bucket
    with _global_bucket_lock:
        _global_bucket = None
    return get_global_bucket()


# ===== 认证接口按 IP 限流 =====
# key = 客户端 IP，value = 该 IP 的令牌桶
_auth_buckets: dict[str, TokenBucket] = {}
_auth_buckets_lock = threading.Lock()


def _get_client_ip(request: Request) -> str:
    """从请求中提取客户端 IP（兼容反代 X-Forwarded-For）。"""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def check_auth_rate_limit(request: Request) -> None:
    """认证接口（登录/注册）按 IP 限流依赖，超限抛 429。

    单个 IP 在容量内可瞬时连续尝试数次，随后按补充速率放行，
    有效防止暴力破解又不会误伤正常用户。
    """
    settings = get_settings()
    ip = _get_client_ip(request)
    with _auth_buckets_lock:
        bucket = _auth_buckets.get(ip)
        if bucket is None:
            bucket = TokenBucket(
                capacity=settings.ratelimit_auth_capacity,
                refill_per_sec=settings.ratelimit_auth_refill,
            )
            _auth_buckets[ip] = bucket
    if not bucket.try_consume(1.0):
        raise HTTPException(
            status_code=429,
            detail="请求过于频繁，请稍后再试（认证接口已限流）",
        )


def auth_bucket_state(request: Request) -> dict[str, Any]:
    """返回某 IP 的认证限流桶状态（供演示/监控接口使用）。"""
    ip = _get_client_ip(request)
    with _auth_buckets_lock:
        bucket = _auth_buckets.get(ip)
    if bucket is None:
        return {"ip": ip, "available": 0.0, "active": False}
    return {"ip": ip, "available": round(bucket.available, 2), "active": True}


# ===== 全局准入中间件 =====
class TokenBucketMiddleware(BaseHTTPMiddleware):
    """对所有 /api/* 请求做全局令牌桶准入控制。

    排除：/api/health（健康检查不占用令牌，便于探活）。
    当全局令牌耗尽（洪峰）时返回 429 + Retry-After。
    """

    def __init__(self, app: Any) -> None:
        super().__init__(app)

    async def dispatch(self, request: Request, call_next: Any) -> Any:
        path = request.url.path
        if path.startswith("/api/") and not path == "/api/health":
            bucket = get_global_bucket()
            if not bucket.try_consume(1.0):
                return JSONResponse(
                    status_code=429,
                    content={
                        "detail": "系统繁忙，已触发准入限流，请稍后再试",
                        "retry_after": 1,
                    },
                    headers={"Retry-After": "1"},
                )
        return await call_next(request)
