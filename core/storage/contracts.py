from typing import Protocol


class Conflict(RuntimeError):
    """Another publisher changed the pointer first."""


class ObjectStore(Protocol):
    def read_bytes(self, key: str) -> bytes: ...
    def write_bytes(self, key: str, data: bytes) -> None: ...
    def exists(self, key: str) -> bool: ...
    def delete(self, key: str) -> None: ...
    def list_keys(self, prefix: str = "") -> list[str]: ...
    def compare_and_swap(self, key: str, previous: bytes | None, data: bytes) -> None: ...


def safe_key(key: str) -> str:
    if "\\" in key or ":" in key or any(p in ("", ".", "..") for p in key.split("/")):
        raise ValueError("Invalid object key")
    return key
