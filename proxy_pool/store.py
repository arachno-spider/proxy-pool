"""SQLite 存储（aiosqlite，全异步）。

评分规则：校验成功 +10，失败 -20，范围 0–100；归零即删除。
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import aiosqlite

from .models import Proxy

SCHEMA = """
CREATE TABLE IF NOT EXISTS proxies (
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
CREATE INDEX IF NOT EXISTS idx_proxies_score ON proxies(score);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class ProxyStore:
    def __init__(self, path: str = "proxies.db"):
        self.path = path
        self._conn: aiosqlite.Connection | None = None
        self._lock = asyncio.Lock()

    async def init(self) -> None:
        if self._conn is not None:
            return
        self._conn = await aiosqlite.connect(self.path)
        await self._conn.executescript(SCHEMA)
        await self._conn.commit()

    async def close(self) -> None:
        if self._conn is not None:
            await self._conn.close()
            self._conn = None

    async def upsert_many(self, proxies: list[Proxy]) -> int:
        if not proxies:
            return 0
        now = _now()
        rows = [
            (p.host, p.port, p.source, p.scheme, p.anonymity, p.address, now)
            for p in proxies
        ]
        async with self._lock:
            await self._conn.executemany(
                """
                INSERT INTO proxies (host, port, source, scheme, anonymity, address, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(host, port, source) DO UPDATE SET
                    scheme = excluded.scheme,
                    anonymity = excluded.anonymity,
                    address = excluded.address
                """,
                rows,
            )
            await self._conn.commit()
        return len(rows)

    async def get_random(self, scheme: str | None = None, min_score: int = 0) -> dict | None:
        sql = "SELECT host, port, source, scheme, anonymity, address, score FROM proxies WHERE score >= ?"
        params: list = [min_score]
        if scheme:
            sql += " AND scheme = ?"
            params.append(scheme)
        sql += " ORDER BY RANDOM() LIMIT 1"
        async with self._conn.execute(sql, params) as cur:
            row = await cur.fetchone()
        if row is None:
            return None
        keys = ("host", "port", "source", "scheme", "anonymity", "address", "score")
        data = dict(zip(keys, row))
        data["proxy"] = f"{data['scheme']}://{data['host']}:{data['port']}"
        return data

    async def record_result(self, proxy: Proxy, ok: bool) -> None:
        delta = 10 if ok else -20
        async with self._lock:
            await self._conn.execute(
                """
                UPDATE proxies SET
                    score = MAX(0, MIN(100, score + ?)),
                    success = success + ?,
                    fail = fail + ?,
                    last_checked = ?
                WHERE host = ? AND port = ? AND source = ?
                """,
                (delta, 1 if ok else 0, 0 if ok else 1, _now(), proxy.host, proxy.port, proxy.source),
            )
            await self._conn.execute("DELETE FROM proxies WHERE score <= 0")
            await self._conn.commit()

    async def stats(self) -> dict:
        async with self._conn.execute("SELECT COUNT(*), AVG(score) FROM proxies") as cur:
            total, avg_score = await cur.fetchone()
        async with self._conn.execute("SELECT source, COUNT(*) FROM proxies GROUP BY source") as cur:
            by_source = {source: count for source, count in await cur.fetchall()}
        return {
            "total": total,
            "avg_score": round(avg_score, 2) if avg_score is not None else None,
            "by_source": by_source,
        }
