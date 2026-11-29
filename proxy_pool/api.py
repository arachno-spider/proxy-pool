"""HTTP API：/get 取代理、/stats 统计、/health 健康检查。"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Query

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
    app.state.settings = settings

    async def require_api_key(
        x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    ) -> None:
        if settings.api_key and x_api_key != settings.api_key:
            raise HTTPException(status_code=401, detail="invalid api key")

    protected = [Depends(require_api_key)]

    @app.get("/health")
    async def health() -> dict:
        return {"status": "ok", "version": __version__}

    @app.get("/get", dependencies=protected)
    async def get_proxy(
        scheme: str | None = Query(default=None, pattern="^(http|https)$"),
        min_score: int = Query(default=0, ge=0, le=100),
        max_age: int | None = Query(default=None, ge=0),
    ) -> dict:
        # 查询参数优先；没传时用 PROXY_MAX_AGE 的默认新鲜度。
        max_age = settings.max_age if max_age is None else max_age
        proxy = await app.state.store.get_random(
            scheme=scheme,
            min_score=min_score,
            max_age=max_age,
        )
        if proxy is None:
            return {"proxy": None}
        return proxy

    @app.get("/stats", dependencies=protected)
    async def stats() -> dict:
        return await app.state.store.stats()

    return app


app = create_app()
