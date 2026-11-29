# proxy-pool

异步代理 IP 池服务，替代 2017 年的 Scrapy 项目 [ipagency](../ipagency)。

原项目的问题：中间件里 `time.sleep(3)` 阻塞 reactor、每个请求都 `count()` 查 Mongo、
Scrapy 1.4 已无法安装。这里用 **FastAPI + httpx + aiosqlite** 重写为独立服务：

- 抓取（默认 4 个源站）→ 解析 → 并发校验 → 评分入库，后台定时循环；
- 每轮除了校验新抓到的代理，还会按 TTL 复验池中过期代理：
  成功 +10、失败 -20，归零淘汰；
- 对外只暴露 HTTP API，爬虫用 `requests`/`httpx` 取一个代理即可，不再耦合 Scrapy；
- 存储默认 SQLite 单文件（WAL），零外部依赖。

## 快速开始

```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pip install -e . --no-deps --no-build-isolation
python -m proxy_pool                      # 默认只监听 127.0.0.1:8000
```

需要局域网/容器外访问时显式指定：

```bash
PROXY_HOST=0.0.0.0 python -m proxy_pool
```

或 Docker：

```bash
docker build -t proxy-pool .
docker run -p 8000:8000 -v $PWD/data:/data proxy-pool
```

## API

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/get?scheme=http&min_score=0&max_age=3600` | 随机返回一个可用代理；无可用时 `{"proxy": null}` |
| GET | `/stats` | 总数、平均分、按来源统计 |
| GET | `/health` | 健康检查（不需要鉴权） |

`scheme` 过滤的是**目标站点协议**：

- `scheme=http`：所有 HTTP 代理；
- `scheme=https`：只返回源站标记为可访问 HTTPS 的代理。
  返回的 `proxy` 仍然是 `http://ip:port`（绝大多数免费代理是 HTTP 代理，
  “HTTPS 代理”通常指能访问 HTTPS 目标，而不是用 TLS 连接代理本身）。

`max_age` 可选，表示只返回在最近 N 秒内校验过的代理。

如果设置了 `PROXY_API_KEY`，`/get` 和 `/stats` 需要带请求头：

```bash
curl -H 'X-API-Key: secret' 'http://127.0.0.1:8000/get?scheme=http'
```

返回示例：

```json
{
  "host": "1.2.3.4",
  "port": 8080,
  "source": "xici",
  "scheme": "http",
  "supports_https": true,
  "proxy": "http://1.2.3.4:8080",
  "score": 100
}
```

## 环境变量

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `PROXY_DB_PATH` | `proxies.db` | SQLite 路径 |
| `PROXY_TEST_URL` | `http://httpbin.org/ip` | 校验代理时访问的 URL |
| `PROXY_TEST_KEYWORD` | 空 | 响应正文必须包含的关键字，防止 200 拦截页被误判 |
| `PROXY_INTERVAL` | `600` | 后台刷新间隔（秒） |
| `PROXY_REVALIDATE_INTERVAL` | `3600` | 池中代理超过多少秒未校验就复验 |
| `PROXY_REVALIDATE_LIMIT` | `200` | 每轮最多复验多少条旧代理 |
| `PROXY_CONCURRENCY` | `50` | 校验并发数 |
| `PROXY_TIMEOUT` | `8` | 单个代理校验超时（秒） |
| `PROXY_MAX_AGE` | 空 | `/get` 默认只返回最近 N 秒校验过的代理；空表示不限制 |
| `PROXY_API_KEY` | 空 | 设置后 `/get`、`/stats` 需要 `X-API-Key` |
| `PROXY_SCHEDULER` | `1` | 设为 `0` 关闭后台调度（只读 API） |
| `PROXY_SOURCES` | 内置 4 个源 | JSON 覆盖抓取源，如 `{"xici":["http://..."]}` |
| `PROXY_HOST` / `PROXY_PORT` | `127.0.0.1` / `8000` | 监听地址（兼容 `HOST`/`PORT`） |

## 评分与复验

- 新代理校验通过后以 `score=100` 入库；
- 每轮调度会取 `last_checked` 超过 `PROXY_REVALIDATE_INTERVAL` 的代理复验；
- 校验成功 `+10`，失败 `-20`，分数归零即删除；
- 失败的新代理不会入库，避免“抓一次就污染池子”。

## 已知限制

- 原 ipagency 的 4 个源站（西刺、goubanjia、66ip、mimvp）多数已改版或下线，
  解析器按 2017 年结构编写并有通用正则兜底；源站失效时只记日志，服务不受影响。
  长期使用建议用 `PROXY_SOURCES` 换成仍在维护的源。
- 校验目标 URL 默认是 httpbin，国内网络可能不通，建议改成自己的可达地址，
  并用 `PROXY_TEST_KEYWORD` 校验响应内容。
- `supports_https` 来自源站标注，目前没有做实际 HTTPS 目标验证。

## 开发

```bash
pytest -q
```

目录结构：

```
proxy_pool/
  config.py     环境变量配置
  models.py     Proxy 数据类
  fetch.py      httpx 抓取 + 重试
  parsers.py    4 个源站解析 + 通用兜底
  validator.py  并发校验
  store.py      aiosqlite 存储、评分与复验查询
  scheduler.py  抓取 → 校验 → 评分循环
  api.py        FastAPI 应用
tests/          解析 / 存储 / 调度 / API / 校验 / 配置
```

CI：`.github/workflows/ci.yml`（Python 3.11/3.12/3.13，`ruff` + `pytest --cov`）。

## License

MIT
