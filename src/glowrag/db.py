from importlib.resources import files

from pgvector.psycopg import register_vector
from psycopg import Connection
from psycopg_pool import ConnectionPool


def open_pool(database_url: str) -> ConnectionPool:
    """Open a pool whose connections understand the vector type."""

    def configure(conn: Connection) -> None:
        conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
        conn.commit()
        register_vector(conn)

    pool: ConnectionPool[Connection] = ConnectionPool(
        database_url, min_size=1, max_size=8, configure=configure, open=False
    )
    pool.open(wait=True, timeout=30)
    return pool


def reset_schema(conn: Connection) -> None:
    conn.execute(files("glowrag").joinpath("schema.sql").read_bytes())
