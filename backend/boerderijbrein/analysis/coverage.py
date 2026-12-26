"""Gegevensdekking per bron. Ontbrekend = onbekend, nooit nul of 'gezond'."""
from __future__ import annotations

from datetime import date, timedelta


def last_complete_day(conn, farm_id: int, source_id: int, metric: str) -> date | None:
    """Bronniveau-regel v1: een dag is volledig als de bron al gegevens van een latere dag leverde.

    Beperking (bewust zichtbaar gemaakt in de demo): ontbrekende melkingen van een deel van de
    dieren binnen een verder geleverde dag worden hiermee NIET gevonden. Zie inspectie.
    """
    r = conn.execute("""SELECT max(business_date) AS m FROM observation
                        WHERE farm_id=%s AND source_id=%s AND metric=%s AND superseded_at IS NULL""",
                     (farm_id, source_id, metric)).fetchone()
    return (r["m"] - timedelta(days=1)) if r["m"] else None


def source_health(conn, farm_id: int, now) -> list[dict]:
    out = []
    for s in conn.execute("SELECT * FROM source WHERE farm_id=%s ORDER BY id", (farm_id,)):
        last_ok = conn.execute("""SELECT max(finished_at) AS t FROM import_run WHERE farm_id=%s AND source_id=%s
                                  AND status='verwerkt'""", (farm_id, s["id"])).fetchone()["t"]
        newest = conn.execute("""SELECT max(observed_at) AS t FROM observation WHERE farm_id=%s AND source_id=%s
                                 AND superseded_at IS NULL""", (farm_id, s["id"])).fetchone()["t"]
        if newest is None:
            newest = conn.execute("SELECT max(recorded_at) AS t FROM farm_event WHERE farm_id=%s AND source_id=%s",
                                  (farm_id, s["id"])).fetchone()["t"]
        if s["code"] == "ENERGIE":
            newest = conn.execute("SELECT max(hour_start) AS t FROM energy_hour WHERE farm_id=%s AND source_id=%s AND superseded_at IS NULL",
                                  (farm_id, s["id"])).fetchone()["t"]
        lag_h = round((now - newest).total_seconds() / 3600, 1) if newest else None
        if s["code"] == "LOKAAL":
            state = "in gebruik"
        elif last_ok is None:
            state = "nog geen gegevens"
        elif s["expected_freshness_hours"] and lag_h is not None and lag_h > s["expected_freshness_hours"]:
            state = "achterstand"
        else:
            state = "actueel"
        q = conn.execute("""SELECT count(*) AS n FROM quarantine_row qr JOIN import_run r ON r.id=qr.import_run_id
                            WHERE qr.farm_id=%s AND r.source_id=%s AND qr.resolved_at IS NULL""", (farm_id, s["id"])).fetchone()["n"]
        out.append({"id": s["id"], "code": s["code"], "name": s["name"], "adapter_id": s["adapter_id"],
                    "support_status": s["support_status"], "last_success": last_ok, "newest_data": newest,
                    "lag_hours": lag_h, "expected_freshness_hours": s["expected_freshness_hours"], "state": state,
                    "open_quarantine": q})
    return out
