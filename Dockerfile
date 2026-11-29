FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY proxy_pool ./proxy_pool
RUN pip install --no-cache-dir .

ENV PROXY_DB_PATH=/data/proxies.db
VOLUME ["/data"]
EXPOSE 8000

CMD ["python", "-m", "proxy_pool"]
