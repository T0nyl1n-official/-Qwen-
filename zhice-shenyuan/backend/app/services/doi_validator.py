"""DOI 验证与降级服务。

在生成参考文献时校验 DOI 有效性：
- 调用 doi.org HEAD 请求验证 DOI 是否可解析
- 无效 DOI 时移除 doi 字段，保留文献其他信息（标题/作者/年份）
- 添加 doi_status 标记（valid / invalid_or_missing）

验证结果缓存到内存，避免同一 DOI 重复请求。
"""

from typing import Any

import httpx
from loguru import logger

# DOI 验证结果缓存：doi -> bool
_doi_cache: dict[str, bool] = {}


async def validate_doi(doi: str) -> bool:
    """通过 doi.org 验证 DOI 是否有效。

    Args:
        doi: DOI 字符串（如 "10.1016/j.marpetgeo.2019.08.004"）

    Returns:
        True 表示 DOI 有效可解析；False 表示无效或请求失败
    """
    if not doi:
        return False

    # 命中缓存
    if doi in _doi_cache:
        return _doi_cache[doi]

    try:
        url = f"https://doi.org/{doi}"
        async with httpx.AsyncClient(
            follow_redirects=True, timeout=10
        ) as client:
            resp = await client.head(url)
            valid = resp.status_code in (200, 301, 302)
            _doi_cache[doi] = valid
            if not valid:
                logger.warning(f"DOI 验证失败（HTTP {resp.status_code}）: {doi}")
            return valid
    except Exception as e:
        logger.warning(f"DOI 验证异常 {doi}: {e}")
        _doi_cache[doi] = False
        return False


def sanitize_reference(ref: dict[str, Any], doi_valid: bool) -> dict[str, Any]:
    """根据 DOI 验证结果清理参考文献。

    无效 DOI 时移除 doi 字段，保留其他信息，添加 doi_status 标记。
    有效 DOI 时保留并标记 doi_status=valid。

    Args:
        ref: 参考文献字典
        doi_valid: DOI 验证结果

    Returns:
        清理后的参考文献字典
    """
    if not doi_valid:
        ref = {k: v for k, v in ref.items() if k != "doi"}
        ref["doi_status"] = "invalid_or_missing"
    else:
        ref["doi_status"] = "valid"
    return ref
