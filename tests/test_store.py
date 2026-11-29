"""存储层单测：upsert、随机取、评分、淘汰、过期代理、统计。"""

import sqlite3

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
            # 传输仍是 http，只是能访问 https 目标
            Proxy("2.2.2.2", 8080, "xici", scheme="http", supports_https=True),
        ]
    )
    picked = await store.get_random(scheme="https")
    assert picked["host"] == "2.2.2.2"
    assert picked["supports_https"] is True
    assert picked["proxy"] == "http://2.2.2.2:8080"


async def test_get_random_returns_none_when_empty(store):
    assert await store.get_random() is None


async def test_get_random_max_age(store):
    proxy = Proxy("1.2.3.4", 8080, "xici")
    await store.upsert_many([proxy])
    await store.record_result(proxy, ok=True)
    assert await store.get_random(max_age=3600) is not None

    await store._db.execute(
        "UPDATE proxies SET last_checked = ? WHERE host = ? AND port = ? AND source = ?",
        ("2000-01-01T00:00:00+00:00", "1.2.3.4", 8080, "xici"),
    )
    await store._db.commit()
    assert await store.get_random(max_age=60) is None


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


async def test_record_many_is_batched(store):
    proxies = [Proxy("1.1.1.1", 80, "x"), Proxy("2.2.2.2", 80, "x")]
    await store.upsert_many(proxies)
    await store.record_many([(proxies[0], True), (proxies[1], False)])
    stats = await store.stats()
    assert stats["avg_score"] == 90.0


async def test_proxy_removed_when_score_hits_zero(store):
    proxy = Proxy("1.2.3.4", 8080, "xici")
    await store.upsert_many([proxy])
    for _ in range(5):
        await store.record_result(proxy, ok=False)
    stats = await store.stats()
    assert stats["total"] == 0


async def test_stale_selects_never_checked_and_old(store):
    proxy = Proxy("1.2.3.4", 8080, "xici")
    await store.upsert_many([proxy])

    # 新入库、从未校验过 -> 应该被挑出来
    assert [p.ip_port for p in await store.stale(0)] == ["1.2.3.4:8080"]

    await store.record_result(proxy, ok=True)
    assert await store.stale(3600) == []
    assert len(await store.stale(-1)) == 1


async def test_upsert_updates_supports_https(store):
    await store.upsert_many([Proxy("1.1.1.1", 8080, "x", supports_https=False)])
    await store.upsert_many([Proxy("1.1.1.1", 8080, "x", supports_https=True)])
    picked = await store.get_random(scheme="https")
    assert picked["host"] == "1.1.1.1"
    assert picked["supports_https"] is True


async def test_migrates_old_schema(tmp_path):
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.executescript(
        """
        CREATE TABLE proxies (
            host         TEXT    NOT NULL,
            port         INTEGER NOT NULL,
            source       TEXT    NOT NULL,
            scheme       TEXT    NOT NULL DEFAULT 'http',
            anonymity    TEXT,
            address      TEXT,
            score        INTEGER NOT NULL DEFAULT 100,
            success      INTEGER NOT NULL DEFAULT 0,
            fail         INTEGER NOT NULL DEFAULT 0,
            last_checked TEXT,
            created_at   TEXT    NOT NULL,
            PRIMARY KEY (host, port, source)
        );
        INSERT INTO proxies (host, port, source, scheme, created_at)
        VALUES ('1.2.3.4', 8080, 'old', 'https', '2020-01-01T00:00:00+00:00');
        """
    )
    conn.commit()
    conn.close()

    store = ProxyStore(str(path))
    await store.init()
    try:
        picked = await store.get_random()
        assert picked["host"] == "1.2.3.4"
        assert picked["scheme"] == "http"
        assert picked["supports_https"] is True
    finally:
        await store.close()
