from core.storage.contracts import Conflict, safe_key


class S3:
    def __init__(self, bucket, prefix="", client=None):
        if client is None:
            import boto3

            client = boto3.client("s3")
        self.client = client
        self.bucket = bucket
        self.prefix = safe_key(prefix.strip("/")) + "/" if prefix.strip("/") else ""

    def _args(self, key):
        return dict(Bucket=self.bucket, Key=self.prefix + safe_key(key))

    def _get(self, key, head=False):
        from botocore.exceptions import ClientError

        try:
            operation = self.client.head_object if head else self.client.get_object
            return operation(**self._args(key))
        except ClientError as exc:
            if exc.response["Error"]["Code"] in ("NoSuchKey", "404", "NotFound"):
                raise FileNotFoundError(key) from exc
            raise

    def read_bytes(self, key):
        return self._get(key)["Body"].read()

    def write_bytes(self, key, data):
        self.client.put_object(**self._args(key), Body=data)

    def exists(self, key):
        try:
            self._get(key, head=True)
            return True
        except FileNotFoundError:
            return False

    def delete(self, key):
        self.client.delete_object(**self._args(key))

    def list_keys(self, prefix=""):
        pages = self.client.get_paginator("list_objects_v2").paginate(
            Bucket=self.bucket, Prefix=self.prefix + prefix
        )
        return sorted(
            item["Key"][len(self.prefix) :] for page in pages for item in page.get("Contents", [])
        )

    def compare_and_swap(self, key, previous, data):
        from botocore.exceptions import ClientError

        condition = {"IfNoneMatch": "*"}
        if previous is not None:
            current = self._get(key)
            if current["Body"].read() != previous:
                raise Conflict(key)
            condition = {"IfMatch": current["ETag"]}
        try:
            self.client.put_object(**self._args(key), Body=data, **condition)
        except ClientError as exc:
            if exc.response["Error"]["Code"] in (
                "PreconditionFailed",
                "ConditionalRequestConflict",
                "409",
                "412",
            ):
                raise Conflict(key) from exc
            raise
