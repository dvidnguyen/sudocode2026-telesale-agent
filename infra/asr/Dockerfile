FROM debian:bookworm-slim AS compiler
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates git build-essential cmake
RUN git init /src && cd /src && git fetch --depth 1 https://github.com/ggml-org/whisper.cpp 2eeeba56e9edd762b4b38467bab96c2517163158 && git checkout FETCH_HEAD && \
    cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DGGML_NATIVE=OFF -DBUILD_SHARED_LIBS=OFF -DWHISPER_BUILD_SERVER=ON && \
    cmake --build build --target whisper-server -j2
FROM python:3.12-slim-bookworm AS local
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY --from=compiler /src/build/bin/whisper-server /usr/local/bin/
ADD --chmod=644 --checksum=sha256:1fc70f774d38eb169993ac391eea357ef47c88757ef72ee5943879b7e8e2bc69 https://huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1/ggml-large-v3-turbo.bin /opt/whisper.bin
COPY --chmod=755 infra/asr/start.sh infra/asr/start.sh
CMD ["/app/infra/asr/start.sh"]
FROM local AS lambda
RUN pip install --no-cache-dir awslambdaric httpx av
COPY config config
COPY core core
COPY adapters adapters
COPY infra/__init__.py infra/
COPY infra/asr/handler.py infra/asr/handler.py
ENTRYPOINT ["python","-m","awslambdaric"]
CMD ["infra.asr.handler.handler"]
