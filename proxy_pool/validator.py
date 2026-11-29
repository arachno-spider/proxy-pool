"""代理可用性校验：带并发上限，任何异常都按不可用处理。"""

from __future__ import annotations

import asyncio
import logging

import httpx

from .models import Proxy

log = logging.getLogger(__name__)


async def check(proxy: Proxy, test_url: str, timeout: float = 8.0) -> bool:
    try:
        async with httpx.AsyncClient(
            proxy=proxy.url,
            timeout=timeout,
            follow_redirects=True,
        ) as client:
            response = await client.get(test_url)
            return response.status_code == 200
    except Exception:  # noqa: BLE001 - 代理失败原因很多，统一视为不可用
        return False


async def validate_many(
    proxies: list[Proxy],
    test_url: str,
    concurrency: int = 50,
    timeout: float = 8.0,
) -> list[Proxy]:
    semaphore = asyncio.Semaphore(concurrency)

    async def one(proxy: Proxy) -> tuple[Proxy, bool]:
        async with semaphore:
            return proxy, await check(proxy, test_url, timeout)

    results = await asyncio.gather(*(one(p) for p in proxies))
    valid = [proxy for proxy, ok in results if ok]
    log.info("校验完成：%d/%d 可用", len(valid), len(proxies))
    return valid
