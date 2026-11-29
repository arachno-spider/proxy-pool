"""HTTP API：/get 取代理、/stats 统计、/health 健康检查。"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Query

from . import __version__
from .config import Settings
from .scheduler import loop as scheduler_loop
from .store import ProxyStore

log = logging.getLogger(__name__)


def create_app(settings: Settings | None = None, store: ProxyStore | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    owns_store = store is None
    store = store or ProxyStore(settings.db_path)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if owns_store:
            await store.init()
            task = asyncio.create_task(scheduler_loop(settings, store)) if settings.scheduler_enabled else None
        else:
            task = None
        try:
            yield
        finally:
            if task is not None:
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
            if owns_store:
                await store.close()

    app = FastAPI(title="proxy-pool", version=__version__, lifespan=lifespan)
    app.state.store = store

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok", "version": __version__}

    @app.get("/get")
    async def get_proxy(
        scheme: str | None = Query(default=None, pattern="^(http|https)$"),
        min_score: int = Query(default=0, ge=0, le=100),
    ) -> dict:
        proxy = await app.state.store.get_random(scheme=scheme, min_score=min_score)
        if proxy is None:
            return {"proxy": None}
        return proxy

    @app.get("/stats")
    async def stats() -> dict:
        return await app.state.store.stats()

    return app


app = create_app()
