"""存储层单测：upsert、随机取、评分、淘汰、统计。"""

import pytest

from proxy_pool.models import Proxy
from proxy_pool.store import ProxyStore


@pytest.fixture
async def store(tmp_path):
    store = ProxyStore(str(tmp_path / "test.db"))
    await store.init()
    yield store
    await store.close()


async def test_upsert_is_idempotent(store):
    proxy = Proxy("1.2.3.4", 8080, "xici")
    assert await store.upsert_many([proxy]) == 1
    assert await store.upsert_many([proxy]) == 1
    stats = await store.stats()
    assert stats["total"] == 1


async def test_get_random_filters_scheme_and_score(store):
    await store.upsert_many(
        [
            Proxy("1.1.1.1", 80, "xici", scheme="http"),
            Proxy("2.2.2.2", 443, "xici", scheme="https"),
        ]
    )
    picked = await store.get_random(scheme="https")
    assert picked["host"] == "2.2.2.2"
    assert picked["proxy"] == "https://2.2.2.2:443"


async def test_get_random_returns_none_when_empty(store):
    assert await store.get_random() is None


async def test_score_up_and_down(store):
    proxy = Proxy("1.2.3.4", 8080, "xici")
    await store.upsert_many([proxy])
    await store.record_result(proxy, ok=False)
    await store.record_result(proxy, ok=False)
    stats = await store.stats()
    assert stats["avg_score"] == 60.0
    await store.record_result(proxy, ok=True)
    stats = await store.stats()
    assert stats["avg_score"] == 70.0


async def test_proxy_removed_when_score_hits_zero(store):
    proxy = Proxy("1.2.3.4", 8080, "xici")
    await store.upsert_many([proxy])
    for _ in range(5):
        await store.record_result(proxy, ok=False)
    stats = await store.stats()
    assert stats["total"] == 0
