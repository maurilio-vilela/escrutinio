# API FastAPI + motor estatístico. Imagem do docker compose (local) e do
# Docker Swarm (deploy/stack.yml).
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

# Pango e fontes para o laudo em PDF (WeasyPrint): Liberation Serif é
# métrica-compatível com Times New Roman (ABNT).
RUN apt-get update \
    && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 \
       libharfbuzz0b fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app/backend

# Dependências primeiro, para aproveitar cache de camadas.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

COPY app ./app
COPY scripts ./scripts
RUN uv sync --frozen --no-dev

ENV ELEICOES_DATA_DIR=/app/data \
    ELEICOES_DUCKDB_PATH=/app/data/eleicoes2026.duckdb

COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh

EXPOSE 8000
# O Swarm só troca o container numa atualização depois que o novo responde.
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health')"
ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
