from __future__ import annotations

from copy import deepcopy
from datetime import date

SEED_MEMORY: dict[str, dict] = {
    "customer-hoa": {
        "customer_id": "customer-hoa",
        "phone": "0918924918",
        "name": "Hoa",
        "honorific": "chị",
        "facts": {
            "room_area_m2": 25,
            "budget_vnd": 5_000_000,
            "product_advised": "SKU-AP-X",
        },
        "last_updated": "2026-10-15",
    }
}


class MockLongTermMemory:
    """In-process profile memory used across different thread IDs."""

    def __init__(self, seed: dict[str, dict] | None = None):
        self._data = deepcopy(seed or SEED_MEMORY)

    def read(self, customer_id: str) -> dict:
        """Đọc profile của một khách hàng."""

        return deepcopy(
            self._data.get(
                customer_id,
                {
                    "customer_id": customer_id,
                    "name": None,
                    "honorific": "anh/chị",
                    "facts": {},
                    "last_updated": None,
                },
            )
        )

    def find_by_phone(self, phone: str) -> dict | None:
        """Tìm profile theo số điện thoại."""

        for profile in self._data.values():
            if profile.get("phone") == phone:
                return deepcopy(profile)
        return None

    def write(self, customer_id: str, key: str, value) -> dict:
        """Ghi một fact vào profile khách hàng."""

        profile = self._data.setdefault(
            customer_id,
            {
                "customer_id": customer_id,
                "name": None,
                "honorific": "anh/chị",
                "facts": {},
                "last_updated": None,
            },
        )
        profile["facts"][key] = value
        profile["last_updated"] = date.today().isoformat()
        return {"ok": True, "customer_id": customer_id, "key": key}


long_term_memory = MockLongTermMemory()
