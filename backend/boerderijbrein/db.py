"""Databasetoegang en migraties (PostgreSQL via psycopg 3)."""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

from . import config

MIGRATIONS = Path(__file__).parent / "migrations"


def connect(url: str | None = None) -> psycopg.Connection:
    return psycopg.connect(url or config.settings.database_url, row_factory=dict_row)


@contextmanager
def transaction(url: str | None = None):
    """Eén transactie: alles of niets."""
    conn = connect(url)
    try:
        with conn.transaction():
            yield conn
    finally:
        conn.close()


def migrate(url: str | None = None) -> list[str]:
    applied = []
    with connect(url) as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS schema_migration (name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())")
        conn.commit()
        done = {r["name"] for r in conn.execute("SELECT name FROM schema_migration")}
        for f in sorted(MIGRATIONS.glob("*.sql")):
            if f.name in done:
                continue
            with conn.transaction():
                conn.execute(f.read_text())
                conn.execute("INSERT INTO schema_migration(name) VALUES (%s)", (f.name,))
            applied.append(f.name)
    return applied


def reset_schema(url: str | None = None) -> None:
    """Alleen voor demo en tests: verwijdert alle tabellen."""
    with connect(url) as conn:
        conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
        conn.commit()
