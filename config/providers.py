"""Deployment selectors. Environment overrides are independent of the deployment label."""

import os

OPTIONS = {
    "DEPLOYMENT_MODE": ("local", "docker", "aws"),
    "ASR_TRANSPORT": ("local", "http", "lambda"),
    "TTS_TRANSPORT": ("http", "lambda"),
    "RAG_TRANSPORT": ("inprocess", "http", "lambda"),
    "VECTOR_STORE_PROVIDER": ("qdrant_server", "qdrant_local"),
    **{
        f"{name}_STORAGE_PROVIDER": ("filesystem", "s3")
        for name in ("INDEX", "DOCUMENT", "RECORDING")
    },
}


def provider(key: str) -> str:
    allowed = OPTIONS[key]
    value = os.getenv(key, allowed[0]).strip().lower()
    if value not in allowed:
        raise ValueError(f"{key} must be one of {allowed}")
    return value


def required(key: str) -> str:
    value = os.getenv(key, "").strip()
    if not value:
        raise ValueError(f"Missing {key}")
    return value


def validate() -> None:
    for key in OPTIONS:
        provider(key)
    for name in ("ASR", "TTS", "RAG"):
        if provider(f"{name}_TRANSPORT") == "lambda":
            required(f"{name}_LAMBDA_FUNCTION")
    if provider("RAG_TRANSPORT") == "lambda":
        required("INDEXER_LAMBDA_FUNCTION")
    if provider("RAG_TRANSPORT") == "http":
        required("RAG_SERVICE_URL")
    for name in ("INDEX", "DOCUMENT", "RECORDING"):
        if provider(f"{name}_STORAGE_PROVIDER") == "s3":
            required(f"{name}_S3_BUCKET")
