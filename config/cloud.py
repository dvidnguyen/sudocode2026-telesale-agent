"""Read deployment secrets once per AWS environment, before importing the application."""

import json
import os

from config.providers import provider, required


def configure(*, runtime: bool):
    if provider("DEPLOYMENT_MODE") != "aws":
        return
    if os.getenv("APP_SECRET_ARN"):
        import boto3

        secrets = boto3.client("secretsmanager")

        def apply(key, allowed):
            data = json.loads(secrets.get_secret_value(SecretId=required(key))["SecretString"])
            for name in allowed:
                if name in data:
                    os.environ[name] = data[name]

        apply("APP_SECRET_ARN", ("HARNESS_POSTGRES_URI", "AUTH_JWT_SECRET"))
        if runtime:
            apply("MODEL_SECRET_ARN", ("DEEPSEEK_API_KEY", "OPENAI_API_KEY", "VLLM_API_KEY"))
    if required("AUTH_REQUIRED").lower() != "true":
        raise RuntimeError("AWS requires authentication")
    check_tls(required("HARNESS_POSTGRES_URI"))


def check_tls(uri):
    from psycopg.conninfo import conninfo_to_dict

    try:
        params = conninfo_to_dict(uri)
    except Exception:
        raise RuntimeError("Invalid PostgreSQL URI") from None
    if params.get("sslmode") not in {"require", "verify-ca", "verify-full"}:
        raise RuntimeError("AWS PostgreSQL URI must require TLS")


def pool_options(uri, size):
    from psycopg_pool import AsyncConnectionPool

    if provider("DEPLOYMENT_MODE") != "aws":
        return {"min_size": min(4, size), "max_size": size}
    check_tls(uri)
    return {
        "min_size": 0,
        "max_size": min(size, int(os.getenv("HARNESS_POSTGRES_POOL_SIZE", "4"))),
        "max_idle": 60,
        "timeout": 12,
        "check": AsyncConnectionPool.check_connection,
    }
