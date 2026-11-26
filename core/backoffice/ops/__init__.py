"""Operations metrics of calls served by the gateway, for the Dashboard page (docs/specs/dashboard-page.md).

- `db.py`: tables `ops_calls`, `ops_turns` (same Postgres as memory and auth). Measurements only: no phone, no text.
- `store.py`: `OpsStore`: writes from the gateway call routes, aggregates for `GET /dashboard/ops`.
- `copilot.py`: how the staff use copilot suggestions, per staff member.
- `issues.py`: counts of the offline review queues (C.5 issues file, knowledge gaps SQLite).
No AI logic.
"""

from core.backoffice.ops.db import init_ops_schema
from core.backoffice.ops.store import OpsStore, percentile

__all__ = ["OpsStore", "init_ops_schema", "percentile"]
