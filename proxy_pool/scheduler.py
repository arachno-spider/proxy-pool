"""调度：抓取 → 解析 →（新代理 + 过期代理）校验 → 评分入库，循环执行。"""

from __future__ import annotations

import asyncio
import logging
import random
from collections.abc import Awaitable, Callable

from .config import Settings
from .fetch import fetch_html
from .models import Proxy
from .parsers import parse
from .store import ProxyStore
from .validator import check_many

log = logging.getLogger(__name__)

Fetcher = Callable[[str], Awaitable[str]]
Checker = Callable[
    [list[Proxy], str, int, float, str | None],
    Awaitable[list[tuple[Proxy, bool]]],
]

FETCH_CONCURRENCY = 5


async def _fetch_all(settings: Settings, fetcher: Fetcher) -> list[Proxy]:
    """并发抓取所有源站；单个源失败只记日志。"""
    jobs = [(source, url) for source, urls in settings.sources.items() for url in urls]
    semaphore = asyncio.Semaphore(FETCH_CONCURRENCY)

    async def one(source: str, url: str) -> tuple[str, str, str | None]:
        async with semaphore:
            try:
                return source, url, await fetcher(url)
            except Exception as exc:  # noqa: BLE001 - 单个源失败不影响整体
                log.warning("抓取 %s 失败: %s", url, exc)
                return source, url, None

    proxies: list[Proxy] = []
    for source, url, html in await asyncio.gather(*(one(s, u) for s, u in jobs)):
        if html is None:
            continue
        parsed = parse(source, html)
        log.info("%s %s -> %d 条", source, url, len(parsed))
        proxies.extend(parsed)
    return proxies


async def run_once(
    settings: Settings,
    store: ProxyStore,
    fetcher: Fetcher = fetch_html,
    checker: Checker = check_many,
) -> int:
    scraped = await _fetch_all(settings, fetcher)

    # 同一 host:port:source 只保留一条；再把 DB 里过期的代理加入本轮校验。
    candidates: dict[tuple[str, int, str], Proxy] = {
        (p.host, p.port, p.source): p for p in scraped
    }
    stale = await store.stale(settings.revalidate_interval, settings.revalidate_limit)
    for proxy in stale:
        candidates.setdefault((proxy.host, proxy.port, proxy.source), proxy)

    if not candidates:
        log.warning("本轮没有可校验的代理：抓取为空且无过期代理")
        return 0

    results = await checker(
        list(candidates.values()),
        settings.test_url,
        settings.concurrency,
        settings.timeout,
        settings.test_keyword,
    )
    valid = [proxy for proxy, ok in results if ok]

    # 只把校验通过的放进池子；失败的旧代理由 record_many 扣分/淘汰，失败的新代理不入库。
    if valid:
        await store.upsert_many(valid)
    await store.record_many(results)

    log.info(
        "本轮：抓取 %d 条，候选 %d 条（过期 %d），可用 %d 条",
        len(scraped),
        len(candidates),
        len(stale),
        len(valid),
    )
    return len(valid)


async def loop(settings: Settings, store: ProxyStore) -> None:
    while True:
        try:
            await run_once(settings, store)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            log.exception("本轮调度异常")
        # 加一点抖动，避免多实例同时打源站。
        jitter = random.uniform(0, min(30.0, max(0.0, settings.interval * 0.1)))
        await asyncio.sleep(max(0, settings.interval) + jitter)
