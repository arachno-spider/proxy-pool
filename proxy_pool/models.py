"""数据模型。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Proxy:
    host: str
    port: int
    source: str
    scheme: str = "http"
    anonymity: str | None = None
    address: str | None = None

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
            "proxy": self.url,
        }
