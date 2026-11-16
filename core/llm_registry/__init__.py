"""Model catalog, provider status and the runtime role config behind the Models page (docs/specs/models-page.md).

- `db.py`: tables `llm_models`, `app_config` (same Postgres as memory and auth).
- `store.py`: `ModelStore` (catalog CRUD + seed), `ConfigStore` (the `runtime` document).
- `providers.py`: which providers exist, whether their key is set, ping + model discovery.
- `runtime.py`: `RuntimeConfig` (roles → model, judge modes, switches), env defaults, validation.
No AI logic: this module only says which model each role uses; `core/loop/llm.build_model` builds it.
"""

from core.llm_registry.db import init_registry_schema
from core.llm_registry.runtime import RuntimeConfig
from core.llm_registry.store import ConfigStore, ModelStore

__all__ = ["ConfigStore", "ModelStore", "RuntimeConfig", "init_registry_schema"]
