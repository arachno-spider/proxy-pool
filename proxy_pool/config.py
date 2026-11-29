"""配置：全部来自环境变量，方便容器化部署。"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

# 原 ipagency 的目标站点；站点结构可能已变化，解析失败只记日志、不影响服务。
# 生产环境建议用 PROXY_SOURCES 覆盖成本地可用的源。
DEFAULT_SOURCES: dict[str, list[str]] = {
    "xici": [
        "http://www.xicidaili.com/nn",
        "http://www.xicidaili.com/nt",
        "http://www.xicidaili.com/wn",
        "http://www.xicidaili.com/wt",
    ],
    "goubanjia": ["http://www.goubanjia.com/free/index.shtml"],
    "ip66": ["http://www.66ip.cn"],
    "mimvp": [
        "https://proxy.mimvp.com/free.php?proxy=in_tp",
        "https://proxy.mimvp.com/free.php?proxy=in_hp",
        "https://proxy.mimvp.com/free.php?proxy=out_tp",
        "https://proxy.mimvp.com/free.php?proxy=out_hp",
    ],
}


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def _env_optional_int(name: str) -> int | None:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() not in {"0", "false", "no", "off"}


def _env_sources(default: dict[str, list[str]]) -> dict[str, list[str]]:
    """PROXY_SOURCES 用 JSON 覆盖默认源，格式：{"xici": ["http://..."]}。"""
    raw = os.environ.get("PROXY_SOURCES")
    if not raw:
        return dict(default)
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("PROXY_SOURCES 必须是 JSON 对象")
        for urls in data.values():
            if not isinstance(urls, list):
                raise ValueError("PROXY_SOURCES 的每个值必须是 URL 数组")
        return {str(source): [str(url) for url in urls] for source, urls in data.items()}
    except (TypeError, ValueError):
        return dict(default)


@dataclass
class Settings:
    db_path: str = "proxies.db"
    test_url: str = "http://httpbin.org/ip"
    test_keyword: str | None = None
    interval: int = 600
    revalidate_interval: int = 3600
    revalidate_limit: int = 200
    concurrency: int = 50
    timeout: float = 8.0
    max_age: int | None = None
    api_key: str | None = None
    scheduler_enabled: bool = True
    sources: dict[str, list[str]] = field(default_factory=lambda: dict(DEFAULT_SOURCES))

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            db_path=os.environ.get("PROXY_DB_PATH", "proxies.db"),
            test_url=os.environ.get("PROXY_TEST_URL", "http://httpbin.org/ip"),
            test_keyword=os.environ.get("PROXY_TEST_KEYWORD") or None,
            interval=_env_int("PROXY_INTERVAL", 600),
            revalidate_interval=_env_int("PROXY_REVALIDATE_INTERVAL", 3600),
            revalidate_limit=_env_int("PROXY_REVALIDATE_LIMIT", 200),
            concurrency=_env_int("PROXY_CONCURRENCY", 50),
            timeout=_env_float("PROXY_TIMEOUT", 8.0),
            max_age=_env_optional_int("PROXY_MAX_AGE"),
            api_key=os.environ.get("PROXY_API_KEY") or None,
            scheduler_enabled=_env_bool("PROXY_SCHEDULER", True),
            sources=_env_sources(DEFAULT_SOURCES),
        )
