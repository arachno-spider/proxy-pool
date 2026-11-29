"""SQLite 存储（aiosqlite，全异步）。

评分规则：校验成功 +10，失败 -20，范围 0–100；归零即删除。
`scheduler` 每轮会对新抓到的代理和过期代理各校验一次，并把结果写回这里。
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import aiosqlite

from .models import Proxy

SCHEMA = """
CREATE TABLE IF NOT EXISTS proxies (
    host           TEXT    NOT NULL,
    port           INTEGER NOT NULL,
    source         TEXT    NOT NULL,
    scheme         TEXT    NOT NULL DEFAULT 'http',
    anonymity      TEXT,
    address        TEXT,
    supports_https INTEGER NOT NULL DEFAULT 0,
    score          INTEGER NOT NULL DEFAULT 100,
    success        INTEGER NOT NULL DEFAULT 0,
    fail           INTEGER NOT NULL DEFAULT 0,
    last_checked   TEXT,
    created_at     TEXT    NOT NULL,
    PRIMARY KEY (host, port, source)
);
CREATE INDEX IF NOT EXISTS idx_proxies_score ON proxies(score);
CREATE INDEX IF NOT EXISTS idx_proxies_last_checked ON proxies(last_checked);
"""

_COLUMNS = "host, port, source, scheme, anonymity, address, supports_https"
_RESULT_SQL = """
UPDATE proxies SET
    score = MAX(0, MIN(100, score + ?)),
    success = success + ?,
    fail = fail + ?,
    last_checked = ?
WHERE host = ? AND port = ? AND source = ?
"""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _before(seconds: int) -> str:
    return (datetime.now(UTC) - timedelta(seconds=seconds)).isoformat(timespec="seconds")


def _row_to_proxy(row) -> Proxy:
    host, port, source, scheme, anonymity, address, supports_https = row[:7]
    return Proxy(
        host=host,
        port=port,
        source=source,
        scheme=scheme,
        anonymity=anonymity,
        address=address,
        supports_https=bool(supports_https),
    )


class ProxyStore:
    def __init__(self, path: str = "proxies.db"):
        self.path = path
        self._conn: aiosqlite.Connection | None = None
        self._lock = asyncio.Lock()

    @property
    def _db(self) -> aiosqlite.Connection:
        if self._conn is None:
            raise RuntimeError("ProxyStore.init() 尚未调用")
        return self._conn

    async def init(self) -> None:
        if self._conn is not None:
            return
        self._conn = await aiosqlite.connect(self.path)
        await self._conn.execute("PRAGMA journal_mode=WAL")
        await self._conn.execute("PRAGMA busy_timeout=5000")
        await self._conn.execute("PRAGMA synchronous=NORMAL")
        await self._conn.executescript(SCHEMA)
        await self._migrate()
        await self._conn.commit()

    async def _migrate(self) -> None:
        """兼容旧库：补上 supports_https 列。"""
        async with self._db.execute("PRAGMA table_info(proxies)") as cur:
            columns = {row[1] for row in await cur.fetchall()}
        if "supports_https" not in columns:
            await self._db.execute(
                "ALTER TABLE proxies ADD COLUMN supports_https INTEGER NOT NULL DEFAULT 0"
            )
        # 旧版本把 "https" 存在 scheme 里，语义其实是“可访问 https 目标”；
        # 统一迁移成 http 传输 + supports_https 标记，避免把 https://ip:port 当代理地址。
        await self._db.execute(
            "UPDATE proxies SET supports_https = 1, scheme = 'http' WHERE scheme = 'https'"
        )

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    async def upsert_many(self, proxies: list[Proxy]) -> int:
        if not proxies:
            return 0
        now = _now()
        rows = [
            (
                p.host,
                p.port,
                p.source,
                p.scheme,
                p.anonymity,
                p.address,
                1 if p.supports_https else 0,
                now,
            )
            for p in proxies
        ]
        async with self._lock:
            await self._db.executemany(
                f"""
                INSERT INTO proxies ({_COLUMNS}, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(host, port, source) DO UPDATE SET
                    scheme = excluded.scheme,
                    anonymity = excluded.anonymity,
                    address = excluded.address,
                    supports_https = excluded.supports_https
                """,
                rows,
            )
            await self._db.commit()
        return len(rows)

    async def get_random(
        self,
        scheme: str | None = None,
        min_score: int = 0,
        max_age: int | None = None,
    ) -> dict | None:
        sql = f"SELECT {_COLUMNS}, score FROM proxies WHERE score >= ?"
        params: list = [min_score]
        if scheme == "https":
            # 免费代理基本都是 HTTP 代理；这里筛的是“能访问 HTTPS 目标”，不是 TLS-to-proxy。
            sql += " AND (supports_https = 1 OR scheme = 'https')"
        elif scheme == "http":
            sql += " AND scheme = 'http'"
        if max_age is not None:
            sql += " AND last_checked IS NOT NULL AND last_checked >= ?"
            params.append(_before(max_age))
        sql += " ORDER BY RANDOM() LIMIT 1"
        async with self._db.execute(sql, params) as cur:
            row = await cur.fetchone()
        if row is None:
            return None
        keys = ("host", "port", "source", "scheme", "anonymity", "address", "supports_https", "score")
        data = dict(zip(keys, row, strict=True))
        data["supports_https"] = bool(data["supports_https"])
        data["proxy"] = f"{data['scheme']}://{data['host']}:{data['port']}"
        return data

    async def record_result(self, proxy: Proxy, ok: bool) -> None:
        await self.record_many([(proxy, ok)])

    async def record_many(self, results: list[tuple[Proxy, bool]]) -> None:
        """批量写校验结果；每轮一次事务，避免每个代理一次 commit。"""
        if not results:
            return
        now = _now()
        rows = [
            (
                10 if ok else -20,
                1 if ok else 0,
                0 if ok else 1,
                now,
                proxy.host,
                proxy.port,
                proxy.source,
            )
            for proxy, ok in results
        ]
        async with self._lock:
            await self._db.executemany(_RESULT_SQL, rows)
            await self._db.execute("DELETE FROM proxies WHERE score <= 0")
            await self._db.commit()

    async def stale(self, older_than_seconds: int, limit: int = 200) -> list[Proxy]:
        """取出超过指定时间未校验的代理，按最久未校验优先。"""
        if limit <= 0:
            return []
        async with self._db.execute(
            f"""
            SELECT {_COLUMNS} FROM proxies
            WHERE score > 0 AND (last_checked IS NULL OR last_checked < ?)
            ORDER BY (last_checked IS NULL) DESC, last_checked ASC
            LIMIT ?
            """,
            (_before(older_than_seconds), limit),
        ) as cur:
            rows = await cur.fetchall()
        return [_row_to_proxy(row) for row in rows]

    async def stats(self) -> dict:
        async with self._db.execute("SELECT COUNT(*), AVG(score) FROM proxies") as cur:
            total, avg_score = await cur.fetchone()
        async with self._db.execute("SELECT source, COUNT(*) FROM proxies GROUP BY source") as cur:
            by_source = {source: count for source, count in await cur.fetchall()}
        return {
            "total": total,
            "avg_score": round(avg_score, 2) if avg_score is not None else None,
            "by_source": by_source,
        }
