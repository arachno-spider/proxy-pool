"""API 单测：用 ASGITransport 直接调用，不启动真实服务器。"""

import httpx
import pytest

from proxy_pool.api import create_app
from proxy_pool.config import Settings
from proxy_pool.models import Proxy
from proxy_pool.store import ProxyStore


@pytest.fixture
async def client(tmp_path):
    store = ProxyStore(str(tmp_path / "api.db"))
    await store.init()
    settings = Settings(db_path=str(tmp_path / "api.db"), scheduler_enabled=False)
    app = create_app(settings, store=store)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, store
    await store.close()


async def test_health(client):
    http, _ = client
    response = await http.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


async def test_get_without_proxies_returns_null(client):
    http, _ = client
    response = await http.get("/get")
    assert response.status_code == 200
    assert response.json() == {"proxy": None}


async def test_get_returns_proxy_and_stats(client):
    http, store = client
    await store.upsert_many([Proxy("1.2.3.4", 8080, "xici")])

    response = await http.get("/get", params={"scheme": "http"})
    assert response.status_code == 200
    data = response.json()
    assert data["proxy"] == "http://1.2.3.4:8080"
    assert data["source"] == "xici"

    stats = (await http.get("/stats")).json()
    assert stats["total"] == 1
    assert stats["by_source"] == {"xici": 1}


async def test_get_rejects_invalid_scheme(client):
    http, _ = client
    response = await http.get("/get", params={"scheme": "ftp"})
    assert response.status_code == 422


async def test_get_https_uses_supports_https(client):
    http, store = client
    await store.upsert_many([Proxy("3.3.3.3", 3128, "xici", supports_https=True)])

    response = await http.get("/get", params={"scheme": "https"})
    assert response.status_code == 200
    data = response.json()
    assert data["proxy"] == "http://3.3.3.3:3128"
    assert data["supports_https"] is True


async def test_api_key_guard(tmp_path):
    store = ProxyStore(str(tmp_path / "api-key.db"))
    await store.init()
    settings = Settings(
        db_path=str(tmp_path / "api-key.db"),
        scheduler_enabled=False,
        api_key="secret",
    )
    app = create_app(settings, store=store)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        assert (await http.get("/get")).status_code == 401
        assert (await http.get("/get", headers={"X-API-Key": "secret"})).status_code == 200
        assert (await http.get("/health")).status_code == 200
    await store.close()
