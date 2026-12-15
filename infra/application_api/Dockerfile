FROM python:3.12-slim-bookworm AS base
COPY --from=ghcr.io/astral-sh/uv:0.11.8 /uv /usr/local/bin/uv
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PATH="/app/.venv/bin:$PATH"
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --extra aws --no-cache
COPY config config
COPY core core
COPY adapters adapters
COPY infra/__init__.py infra/
COPY gateway gateway
COPY BTC-Data-Vong1-TEAMS/catalog BTC-Data-Vong1-TEAMS/catalog
COPY infra/application_api infra/application_api
FROM base AS local
CMD ["uvicorn","infra.application_api.handler:app","--host","0.0.0.0","--port","8000"]
FROM base AS lambda
RUN uv pip install --no-cache awslambdaric
ENTRYPOINT ["python","-m","awslambdaric"]
CMD ["infra.application_api.handler.handler"]
