"""Customer identification (docs/architecture/identity/README.md).

- `resolve.py`   call start: channel identity → `state.customer`
- `evidence.py`  per turn: the only place that changes `state.customer`
- `extract.py`   phone regex, PII masking before a decider call
- `decide.py`    question sets per status + `Decider` (`LLMDecider`, `FakeDecider`; Jev later)
- `bench/`       decider benchmark: `python -m core.identity.bench`
- `model.py`     `Customer`, `Candidate`, status values
"""

from core.identity.evidence import identify_turn
from core.identity.model import Customer
from core.identity.resolve import resolve

__all__ = ["Customer", "identify_turn", "resolve"]
