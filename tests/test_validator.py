"""校验逻辑单测：用 respx 拦截 httpx，不产生真实网络请求。"""

import httpx
import respx

from proxy_pool.models import Proxy
from proxy_pool.validator import check, validate_many

PROXY = Proxy("1.2.3.4", 8080, "xici")


@respx.mock
async def test_check_ok():
    respx.get("https://httpbin.org/ip").mock(return_value=httpx.Response(200, text="1.2.3.4"))
    assert await check(PROXY, "https://httpbin.org/ip") is True


@respx.mock
async def test_check_non_200_is_false():
    respx.get("https://httpbin.org/ip").mock(return_value=httpx.Response(502))
    assert await check(PROXY, "https://httpbin.org/ip") is False


@respx.mock
async def test_check_error_is_false():
    respx.get("https://httpbin.org/ip").mock(side_effect=httpx.ConnectError("boom"))
    assert await check(PROXY, "https://httpbin.org/ip") is False


@respx.mock
async def test_validate_many_filters_unavailable():
    respx.get("https://httpbin.org/ip").mock(return_value=httpx.Response(200))
    proxies = [Proxy("1.1.1.1", 80, "xici"), Proxy("2.2.2.2", 80, "xici")]
    valid = await validate_many(proxies, "https://httpbin.org/ip", concurrency=2, timeout=2)
    assert len(valid) == 2
