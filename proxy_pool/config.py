"""配置：全部来自环境变量，方便容器化部署。"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

# 原 ipagency 的目标站点；站点结构可能已变化，解析失败只记日志、不影响服务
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


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


@dataclass
class Settings:
    db_path: str = "proxies.db"
    test_url: str = "http://httpbin.org/ip"
    interval: int = 600
    concurrency: int = 50
    timeout: float = 8.0
    scheduler_enabled: bool = True
    sources: dict[str, list[str]] = field(default_factory=lambda: dict(DEFAULT_SOURCES))

    @classmethod
    def from_env(cls) -> "Settings":
        return cls(
            db_path=os.environ.get("PROXY_DB_PATH", "proxies.db"),
            test_url=os.environ.get("PROXY_TEST_URL", "http://httpbin.org/ip"),
            interval=_env_int("PROXY_INTERVAL", 600),
            concurrency=_env_int("PROXY_CONCURRENCY", 50),
            timeout=_env_float("PROXY_TIMEOUT", 8.0),
            scheduler_enabled=os.environ.get("PROXY_SCHEDULER", "1") != "0",
        )
