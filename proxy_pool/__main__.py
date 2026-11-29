"""入口：python -m proxy_pool"""

from __future__ import annotations

import argparse
import logging
import os

import uvicorn

from .api import app


def main() -> None:
    parser = argparse.ArgumentParser(description="proxy-pool 异步代理池服务")
    parser.add_argument(
        "--host",
        default=os.environ.get("PROXY_HOST") or os.environ.get("HOST") or "127.0.0.1",
        help="监听地址（默认读 PROXY_HOST/HOST，否则 127.0.0.1）",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("PROXY_PORT") or os.environ.get("PORT") or "8000"),
        help="监听端口（默认读 PROXY_PORT/PORT，否则 8000）",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
