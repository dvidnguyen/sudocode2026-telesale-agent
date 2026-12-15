FROM python:3.12-slim-bookworm AS local
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HOME=/tmp/hf HOME=/tmp
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml .
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu && \
    python -c "import tomllib; print(*tomllib.load(open('pyproject.toml','rb'))['project']['optional-dependencies']['rag'], sep='\\n')" > /tmp/rag.txt && \
    pip install --no-cache-dir -r /tmp/rag.txt fastapi uvicorn filelock boto3
COPY config config
COPY core core
COPY adapters adapters
COPY infra/__init__.py infra/
COPY infra/rag infra/rag
CMD ["uvicorn","infra.rag.server:app","--host","0.0.0.0","--port","8013"]
FROM local AS lambda
RUN pip install --no-cache-dir awslambdaric
ENTRYPOINT ["python","-m","awslambdaric"]
CMD ["infra.rag.handler.handler"]
