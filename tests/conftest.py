import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from psycopg import Connection, connect
from psycopg.conninfo import make_conninfo
from psycopg_pool import ConnectionPool

from glowrag.config import get_settings
from glowrag.db import open_pool
from glowrag.embeddings import Embedder
from glowrag.ingest import ingest, sample_corpus

TEST_DB = "glowrag_test"


@pytest.fixture(scope="session")
def embedder() -> Embedder:
    return Embedder(get_settings().cache_dir)


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    """Create a throwaway database, so tests never touch an ingested corpus."""
    admin_url = get_settings().database_url
    with connect(admin_url, autocommit=True) as conn:
        conn.execute(f"DROP DATABASE IF EXISTS {TEST_DB} WITH (FORCE)")
        conn.execute(f"CREATE DATABASE {TEST_DB}")
        yield make_conninfo(admin_url, dbname=TEST_DB)
        conn.execute(f"DROP DATABASE {TEST_DB} WITH (FORCE)")


@pytest.fixture(scope="session")
def pool(database_url: str, embedder: Embedder) -> Iterator[ConnectionPool]:
    with open_pool(database_url) as pool:
        with pool.connection() as conn:
            ingest(conn, embedder, sample_corpus())
        yield pool


@pytest.fixture
def conn(pool: ConnectionPool) -> Iterator[Connection]:
    with pool.connection() as conn:
        yield conn


@pytest.fixture
def client(
    pool: ConnectionPool, database_url: str, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    for name in [name for name in os.environ if name.startswith("GLOWRAG_LLM")]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("GLOWRAG_DATABASE_URL", database_url)
    monkeypatch.setenv("GLOWRAG_LLM_BASE_URL", "")
    get_settings.cache_clear()
    from glowrag.api import app

    with TestClient(app) as client:
        yield client
    get_settings.cache_clear()
