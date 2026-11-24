"""Repo-wide test settings."""

import asyncio
import os
import sys

import pytest

# Unit tests never load the ~800 MB seq2seq normalization model; set it to "on" to test with the model.
os.environ.setdefault("HARNESS_NORMALIZATION_MODEL", "off")

# Unit tests never call the TypeSafe API, whatever the developer's .env says about Jev. An empty value reads as
# unset (`optional_env`) and `load_env_file` never overrides a variable that exists, so .env cannot turn Jev back on;
# tests that need a mode pass it to `Judge(...)` or use monkeypatch.setenv.
for _name in ("HARNESS_JUDGE", "HARNESS_JUDGE_VERIFY", "HARNESS_JUDGE_APPROVE"):
    os.environ[_name] = ""

# Gateway tests must not read or mutate the live `c5` schema unless a test opts in with a throwaway schema.
os.environ["C5_SYNTHETIC_AUTHORIZED"] = "false"


@pytest.fixture(scope="session")
def event_loop_policy():
    if sys.platform == "win32":
        return asyncio.WindowsSelectorEventLoopPolicy()
    return asyncio.DefaultEventLoopPolicy()


@pytest.fixture(autouse=True)
def _clean_asr_env(monkeypatch):
    """Tests ignore the developer's ASR_* variables (an earlier test may have loaded .env in the same run)."""
    for name in [n for n in os.environ if n.startswith("ASR_")]:
        monkeypatch.delenv(name, raising=False)
