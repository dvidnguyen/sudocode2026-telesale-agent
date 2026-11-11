"""Compatibility package for the BTC simulator source tree.

The simulator code lives under the project-named folder "BTC-Data-Vong1-TEAMS".
When the repository is invoked directly from its root, Python does not automatically
add that folder to the import path, so we expose the nested package as a normal
root-level `simulator` package.
"""

from __future__ import annotations

import sys
from pathlib import Path

_repo_root = Path(__file__).resolve().parent.parent
_simulator_root = (_repo_root / "BTC-Data-Vong1-TEAMS" / "simulator").resolve()
if str(_repo_root / "BTC-Data-Vong1-TEAMS") not in sys.path:
    sys.path.insert(0, str(_repo_root / "BTC-Data-Vong1-TEAMS"))

__path__ = [str(_simulator_root), *list(__path__)]
