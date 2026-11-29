"""代理可用性校验：带并发上限，任何异常都按不可用处理。"""

from __future__ import annotations

import asyncio
import logging

import httpx

from .models import Proxy

log = logging.getLogger(__name__)


async def check(
    proxy: Proxy,
    test_url: str,
    timeout: float = 8.0,
    keyword: str | None = None,
) -> bool:
    try:
        # trust_env=False：避免环境变量里的 HTTP_PROXY / SSL_CERT_* 影响校验结果。
        async with httpx.AsyncClient(
            proxy=proxy.url,
            timeout=timeout,
            follow_redirects=True,
            trust_env=False,
        ) as client:
            response = await client.get(test_url)
            if response.status_code != 200:
                return False
            if keyword and keyword not in response.text:
                # 防止代理返回 200 的登录页/拦截页被误判为可用。
                return False
            return True
    except Exception:  # noqa: BLE001 - 代理失败原因很多，统一视为不可用
        return False


async def check_many(
    proxies: list[Proxy],
    test_url: str,
    concurrency: int = 50,
    timeout: float = 8.0,
    keyword: str | None = None,
) -> list[tuple[Proxy, bool]]:
    """返回 (proxy, ok) 列表；scheduler 需要失败结果来扣分。"""
    semaphore = asyncio.Semaphore(max(1, concurrency))

    async def one(proxy: Proxy) -> tuple[Proxy, bool]:
        async with semaphore:
            return proxy, await check(proxy, test_url, timeout, keyword)

    results = await asyncio.gather(*(one(proxy) for proxy in proxies))
    ok_count = sum(1 for _, ok in results if ok)
    log.info("校验完成：%d/%d 可用", ok_count, len(proxies))
    return results


async def validate_many(
    proxies: list[Proxy],
    test_url: str,
    concurrency: int = 50,
    timeout: float = 8.0,
    keyword: str | None = None,
) -> list[Proxy]:
    results = await check_many(proxies, test_url, concurrency, timeout, keyword)
    return [proxy for proxy, ok in results if ok]
