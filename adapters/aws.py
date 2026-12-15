import json
from functools import lru_cache


@lru_cache
def lambda_client(timeout):
    import boto3
    from botocore.config import Config

    return boto3.client(
        "lambda",
        config=Config(connect_timeout=2, read_timeout=timeout, retries={"total_max_attempts": 1}),
    )


def invoke(function, event, timeout=30):
    response = lambda_client(timeout).invoke(
        FunctionName=function, Payload=json.dumps(event, ensure_ascii=False).encode()
    )
    body = response["Payload"].read()
    if response.get("FunctionError"):
        raise RuntimeError(f"Lambda failed: {function}")
    return json.loads(body)
