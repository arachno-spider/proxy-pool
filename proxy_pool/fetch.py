"""抓取源站页面：httpx + 超时 + 指数退避重试。"""

from __future__ import annotations

import asyncio
import logging

import httpx

log = logging.getLogger(__name__)

DEFAULT_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


async def fetch_html(url: str, timeout: float = 15.0, retries: int = 2) -> str:
    async with httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=True,
        headers={"User-Agent": DEFAULT_UA, "Accept-Language": "zh-CN,zh;q=0.9"},
    ) as client:
        last_error: Exception | None = None
        for attempt in range(retries + 1):
            try:
                response = await client.get(url)
                if response.status_code == 200:
                    return response.text
                last_error = RuntimeError(f"HTTP {response.status_code}")
            except httpx.HTTPError as exc:
                last_error = exc
            if attempt < retries:
                await asyncio.sleep(1.5**attempt)
    raise RuntimeError(f"抓取失败 {url}: {last_error}")
