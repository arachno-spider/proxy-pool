"""调度：抓取 → 解析 → 校验 → 入库，循环执行。"""

from __future__ import annotations

import asyncio
import logging

from .config import Settings
from .fetch import fetch_html
from .models import Proxy
from .parsers import parse
from .store import ProxyStore
from .validator import validate_many

log = logging.getLogger(__name__)


async def run_once(settings: Settings, store: ProxyStore, fetcher=fetch_html) -> int:
    proxies: list[Proxy] = []
    for source, urls in settings.sources.items():
        for url in urls:
            try:
                html = await fetcher(url)
            except Exception as exc:  # noqa: BLE001 - 单个源失败不影响整体
                log.warning("抓取 %s 失败: %s", url, exc)
                continue
            parsed = parse(source, html)
            log.info("%s %s -> %d 条", source, url, len(parsed))
            proxies.extend(parsed)

    unique = {(p.host, p.port, p.source): p for p in proxies}
    proxies = list(unique.values())
    if not proxies:
        log.warning("本轮未解析到任何代理，源站可能已改版")
        return 0

    valid = await validate_many(proxies, settings.test_url, settings.concurrency, settings.timeout)
    if valid:
        await store.upsert_many(valid)
    log.info("本轮入库：%d 条", len(valid))
    return len(valid)


async def loop(settings: Settings, store: ProxyStore) -> None:
    while True:
        try:
            await run_once(settings, store)
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            log.exception("本轮调度异常")
        await asyncio.sleep(settings.interval)
