"""调度层单测：新代理入库、旧代理复验、失败扣分、新失败不入库。"""

import pytest

from proxy_pool.config import Settings
from proxy_pool.models import Proxy
from proxy_pool.scheduler import run_once
from proxy_pool.store import ProxyStore

HTML = "<div>1.2.3.4:8080 6.6.6.6:8080</div>"


@pytest.fixture
async def store(tmp_path):
    store = ProxyStore(str(tmp_path / "scheduler.db"))
    await store.init()
    yield store
    await store.close()


async def fake_fetcher(url: str) -> str:
    return HTML


async def fake_checker(proxies, test_url, concurrency, timeout, keyword=None):
    # 1.2.3.4（新）和 5.6.7.8（旧）可用，6.6.6.6（新）和 9.9.9.9（旧）不可用
    return [(proxy, proxy.host in {"1.2.3.4", "5.6.7.8"}) for proxy in proxies]


async def test_run_once_scores_new_and_existing(store):
    good_old = Proxy("5.6.7.8", 8080, "old")
    bad_old = Proxy("9.9.9.9", 8080, "old")
    await store.upsert_many([good_old, bad_old])
    await store.record_result(good_old, ok=False)  # 100 -> 80

    settings = Settings(
        sources={"x": ["http://example.invalid"]},
        scheduler_enabled=False,
        revalidate_interval=-1,  # 测试中强制复验所有旧代理
        revalidate_limit=10,
    )
    assert await run_once(settings, store, fetcher=fake_fetcher, checker=fake_checker) == 2

    cur = await store._db.execute("SELECT host, score, last_checked FROM proxies")
    rows = await cur.fetchall()
    scores = {host: score for host, score, _ in rows}
    assert scores == {"1.2.3.4": 100, "5.6.7.8": 90, "9.9.9.9": 80}
    assert "6.6.6.6" not in scores, "校验失败的新代理不应入库"
    assert all(last_checked for _, _, last_checked in rows)


async def test_run_once_without_candidates_returns_zero(store):
    called = False

    async def checker(proxies, test_url, concurrency, timeout, keyword=None):
        nonlocal called
        called = True
        return []

    settings = Settings(sources={}, scheduler_enabled=False, revalidate_interval=3600)
    assert await run_once(settings, store, fetcher=fake_fetcher, checker=checker) == 0
    assert called is False
