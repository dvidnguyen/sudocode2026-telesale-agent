FROM python:3.12-slim-bookworm AS local
COPY --from=ghcr.io/astral-sh/uv:0.11.8 /uv /usr/local/bin/uv
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends git libsndfile1 libgomp1 && rm -rf /var/lib/apt/lists/*
RUN git init . && git fetch --depth 1 https://github.com/pnnbao97/VieNeu-TTS e5013a1cadc2c754e292edc89bc7da0abfb42c96 && git checkout FETCH_HEAD && uv sync --no-dev --no-cache
ENV PATH="/app/.venv/bin:$PATH" PYTHONPATH=/app HOST=0.0.0.0 PORT=8011 VIENEU_BACKEND=onnx VIENEU_PRECISION=fp32 HF_HOME=/tmp/hf
COPY infra/tts/server.py /app/server.py
CMD ["python","server.py"]
FROM local AS lambda
COPY --from=public.ecr.aws/awsguru/aws-lambda-adapter:0.9.1 /lambda-adapter /opt/extensions/lambda-adapter
ENV AWS_LWA_PORT=8011 AWS_LWA_READINESS_CHECK_PATH=/health AWS_LWA_INVOKE_MODE=response_stream AWS_LWA_ASYNC_INIT=true HOME=/tmp
