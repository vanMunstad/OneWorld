"""Duurzame opdrachten (outbox). Altijd in dezelfde transactie als de wijziging aanmaken."""
from __future__ import annotations

import json


def enqueue(conn, farm_id: int, kind: str, payload: dict | None = None) -> int:
    row = conn.execute(
        "INSERT INTO job (farm_id, kind, payload) VALUES (%s, %s, %s) RETURNING id",
        (farm_id, kind, json.dumps(payload or {})),
    ).fetchone()
    return row["id"]


def pending(conn, farm_id: int) -> int:
    return conn.execute("SELECT count(*) AS n FROM job WHERE farm_id=%s AND done_at IS NULL", (farm_id,)).fetchone()["n"]
