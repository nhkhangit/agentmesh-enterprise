FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    AGENTMESH_DB=/data/agentmesh.db

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src

RUN pip install --no-cache-dir ".[server]" \
    && useradd -u 10001 -m agentmesh \
    && mkdir -p /data \
    && chown -R 10001:10001 /app /data

USER 10001

EXPOSE 8090

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8090/health', timeout=3)"

CMD ["uvicorn", "agentmesh.server.fastapi_app:create_fastapi_app", "--factory", "--host", "0.0.0.0", "--port", "8090"]
