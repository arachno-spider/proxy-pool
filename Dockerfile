FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY proxy_pool ./proxy_pool
RUN pip install --no-cache-dir .

ENV PROXY_DB_PATH=/data/proxies.db
ENV HOST=0.0.0.0
VOLUME ["/data"]
EXPOSE 8000

CMD ["python", "-m", "proxy_pool"]
