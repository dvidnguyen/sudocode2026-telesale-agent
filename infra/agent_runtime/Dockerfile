FROM python:3.12-slim-bookworm AS base
COPY --from=ghcr.io/astral-sh/uv:0.11.8 /uv /usr/local/bin/uv
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PATH="/app/.venv/bin:$PATH"
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --extra aws --no-cache
RUN uv sync --frozen --no-dev --no-install-project --extra aws --extra voice-frontend --no-cache && uv pip install --no-cache "av>=12"
ADD --chmod=644 --checksum=sha256:fe5eb64fa2e4154c83f8e4935e82871c850c154387ee892e0ab65fe179e7d8c9 https://huggingface.co/kimtos-labs/denoiser-dfn3/resolve/888f33c41851d7168ae31c3637c323b9e2f3c2a4/denoiser_model.onnx models/voice/denoise/dfn3_stream.onnx
ADD --chmod=644 --checksum=sha256:f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31 https://raw.githubusercontent.com/snakers4/silero-vad/57053ec6ef95ab4704d380e3ff5b98c2f093586c/src/silero_vad/data/silero_vad.onnx models/voice/vad/silero_vad.onnx
COPY config config
COPY core core
COPY adapters adapters
COPY infra/__init__.py infra/
COPY gateway gateway
COPY mcp_servers mcp_servers
COPY app.py .
COPY eval eval
COPY simulator simulator
COPY BTC-Data-Vong1-TEAMS BTC-Data-Vong1-TEAMS
COPY knowledge knowledge
COPY infra/agent_runtime infra/agent_runtime
EXPOSE 8080
CMD ["uvicorn","infra.agent_runtime.main:app","--host","0.0.0.0","--port","8080","--workers","1"]
