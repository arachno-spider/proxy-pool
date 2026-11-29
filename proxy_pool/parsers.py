"""HTML 解析：把各代理站页面转成 Proxy 列表。

注意：这些站点 2017 年后大多改版，解析失败不会让服务崩溃，只会记录日志。
解析规则保留自原 ipagency 项目，并补了通用兜底（正则提取 ip:port）。
"""

from __future__ import annotations

import re

from bs4 import BeautifulSoup

from .models import Proxy

IP_PORT_RE = re.compile(r"(\d{1,3}(?:\.\d{1,3}){3})\s*:\s*(\d{2,5})")


def _soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "lxml")


def _text(node) -> str:
    return node.get_text(" ", strip=True) if node is not None else ""


def _valid_host(host: str) -> bool:
    parts = host.split(".")
    return len(parts) == 4 and all(p.isdigit() and 0 <= int(p) <= 255 for p in parts)


def _supports_https(value) -> bool:
    """源站的“类型”列通常表示可访问 https 目标，而不是 TLS-to-proxy。"""
    return "https" in str(value or "").lower()


def _make(
    host: str,
    port,
    source: str,
    anonymity: str | None = None,
    address: str | None = None,
    supports_https: bool = False,
) -> Proxy | None:
    host = str(host).strip()
    try:
        port = int(str(port).strip())
    except (TypeError, ValueError):
        return None
    if not _valid_host(host) or not 1 <= port <= 65535:
        return None
    return Proxy(
        host=host,
        port=port,
        source=source,
        scheme="http",
        anonymity=anonymity or None,
        address=address or None,
        supports_https=supports_https,
    )


def parse_xici(html: str) -> list[Proxy]:
    soup = _soup(html)
    out: list[Proxy] = []
    for tr in soup.select("#ip_list tr"):
        tds = tr.find_all("td")
        if len(tds) < 6:
            continue
        proxy = _make(
            _text(tds[1]),
            _text(tds[2]),
            "xici",
            anonymity=_text(tds[4]),
            address=_text(tds[3]),
            supports_https=_supports_https(_text(tds[5])),
        )
        if proxy:
            out.append(proxy)
    return out


def parse_goubanjia(html: str) -> list[Proxy]:
    soup = _soup(html)
    out: list[Proxy] = []
    for tr in soup.select("#list table tr"):
        tds = tr.find_all("td")
        if len(tds) < 3:
            continue
        match = IP_PORT_RE.search(_text(tds[0]))
        if not match:
            continue
        proxy = _make(
            match.group(1),
            match.group(2),
            "goubanjia",
            anonymity=_text(tds[1]),
            supports_https=_supports_https(_text(tds[2])),
        )
        if proxy:
            out.append(proxy)
    return out


def parse_ip66(html: str) -> list[Proxy]:
    soup = _soup(html)
    out: list[Proxy] = []
    for tr in soup.select("table tr"):
        tds = tr.find_all("td")
        if len(tds) < 4:
            continue
        proxy = _make(_text(tds[0]), _text(tds[1]), "ip66", anonymity=_text(tds[3]))
        if proxy:
            out.append(proxy)
    return out


def parse_generic(html: str, source: str = "generic") -> list[Proxy]:
    soup = _soup(html)
    seen: set[tuple[str, str]] = set()
    out: list[Proxy] = []
    for host, port in IP_PORT_RE.findall(soup.get_text(" ")):
        if (host, port) in seen:
            continue
        seen.add((host, port))
        proxy = _make(host, port, source)
        if proxy:
            out.append(proxy)
    return out


PARSERS = {
    "xici": parse_xici,
    "goubanjia": parse_goubanjia,
    "ip66": parse_ip66,
    "mimvp": lambda html: parse_generic(html, "mimvp"),
}


def parse(source: str, html: str) -> list[Proxy]:
    parser = PARSERS.get(source, lambda h: parse_generic(h, source))
    return parser(html)
