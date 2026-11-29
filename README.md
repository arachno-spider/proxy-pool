# proxy-pool

异步代理 IP 池服务，替代 2017 年的 Scrapy 项目 [ipagency](../ipagency)。

原项目的问题：中间件里 `time.sleep(3)` 阻塞 reactor、每个请求都 `count()` 查 Mongo、
Scrapy 1.4 已无法安装。这里用 **FastAPI + httpx + aiosqlite** 重写为独立服务：

- 抓取（4 个源站）→ 解析 → 并发校验 → 评分入库，后台定时循环；
- 对外只暴露 HTTP API，爬虫用 `requests`/`httpx` 取一个代理即可，不再耦合 Scrapy；
- 存储默认 SQLite 单文件，零外部依赖；验证失败 -20 分、成功 +10 分，归零淘汰。

## 快速开始

```bash
python3.11 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python -m proxy_pool                      # http://127.0.0.1:8000
```

或 Docker：

```bash
docker build -t proxy-pool .
docker run -p 8000:8000 -v $PWD/data:/data proxy-pool
```

## API

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/get?scheme=http&min_score=0` | 随机返回一个可用代理；无可用时 `{"proxy": null}` |
| GET | `/stats` | 总数、平均分、按来源统计 |
| GET | `/health` | 健康检查 |

```bash
curl 'http://127.0.0.1:8000/get?scheme=http'
# {"host":"1.2.3.4","port":8080,"source":"xici","scheme":"http",...,"proxy":"http://1.2.3.4:8080"}
```

## 环境变量

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `PROXY_DB_PATH` | `proxies.db` | SQLite 路径 |
| `PROXY_TEST_URL` | `http://httpbin.org/ip` | 校验代理时访问的 URL |
| `PROXY_INTERVAL` | `600` | 后台刷新间隔（秒） |
| `PROXY_CONCURRENCY` | `50` | 校验并发数 |
| `PROXY_TIMEOUT` | `8` | 单个代理校验超时（秒） |
| `PROXY_SCHEDULER` | `1` | 设为 `0` 关闭后台调度（只读 API） |
| `HOST` / `PORT` | `0.0.0.0` / `8000` | 监听地址 |

## 已知限制

- 原 ipagency 的 4 个源站（西刺、goubanjia、66ip、mimvp）多数已改版或下线，
  解析器按 2017 年结构编写并有通用正则兜底；源站失效时只记日志，服务不受影响。
  若长期使用，建议把 `config.DEFAULT_SOURCES` 换成仍在维护的源。
- 校验目标 URL 默认是 httpbin，国内网络可能不通，建议改成自己的可达地址。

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
  store.py      aiosqlite 存储与评分
  scheduler.py  定时循环
  api.py        FastAPI 应用
tests/          解析 / 存储 / API / 校验
```

CI：`.github/workflows/ci.yml`（Python 3.11/3.12，`pytest`）。

## License

MIT
