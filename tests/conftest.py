"""Isolation for synthetic C5 integration tests; requires a disposable PostgreSQL URI."""
import asyncio
import sys
import os
import uuid

try:
    import psycopg
    from psycopg import sql
except ImportError:
    psycopg = None
    sql = None
import pytest


@pytest.fixture(scope="session")
def event_loop_policy():
    if sys.platform == "win32":
        return asyncio.WindowsSelectorEventLoopPolicy()
    return asyncio.DefaultEventLoopPolicy()


@pytest.fixture(autouse=True)
def c5_open_review(monkeypatch):
    """Route tests act without an account and without the extra model call; the tests of those gates turn them on."""
    monkeypatch.setenv("C5_REVIEW_LOGIN", "false")
    monkeypatch.setenv("C5_CONFLICT_CHECK", "false")


@pytest.fixture(autouse=True)
def c5_test_schema(request, monkeypatch):
    name = request.node.path.name
    if not (name.startswith('test_c5') or name == 'test_knowledge_gap.py'):
        yield
        return
    uri = os.environ.get('C5_TEST_POSTGRES_URI')
    if not uri:
        # Never fall back to the developer's configured database.
        monkeypatch.setenv('HARNESS_POSTGRES_URI', '')
        monkeypatch.setenv('C5_POSTGRES_SCHEMA', 'c5_unconfigured')
        yield
        return
    schema = 'c5_test_' + uuid.uuid4().hex
    monkeypatch.setenv('HARNESS_POSTGRES_URI', uri)
    monkeypatch.setenv('C5_POSTGRES_SCHEMA', schema)
    yield
    with psycopg.connect(uri,autocommit=True) as conn:
        conn.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(schema)))
