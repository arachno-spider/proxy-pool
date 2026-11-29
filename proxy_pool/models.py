"""数据模型。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Proxy:
    host: str
    port: int
    source: str
    scheme: str = "http"  # 代理本身的传输协议，绝大多数免费代理是 http
    anonymity: str | None = None
    address: str | None = None
    supports_https: bool = False  # 是否能访问 https 目标，不等于用 TLS 连代理

    @property
    def ip_port(self) -> str:
        return f"{self.host}:{self.port}"

    @property
    def url(self) -> str:
        return f"{self.scheme}://{self.ip_port}"

    def as_dict(self) -> dict:
        return {
            "host": self.host,
            "port": self.port,
            "source": self.source,
            "scheme": self.scheme,
            "anonymity": self.anonymity,
            "address": self.address,
            "supports_https": self.supports_https,
            "proxy": self.url,
        }
