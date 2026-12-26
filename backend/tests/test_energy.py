"""Zonnestroom en melkkoeling: import, energiebalans, dekking en de grens 'alleen advies'."""
from datetime import date

import pytest
from fastapi.testclient import TestClient

from boerderijbrein import db
from boerderijbrein.analysis import energy
from boerderijbrein.api import app
from boerderijbrein.importer.pipeline import import_file

from .conftest import farm_id

H = {"X-Gebruiker": "demo-eigenaar"}


@pytest.fixture
def client(demo_loaded):
    with TestClient(app) as c:
        yield c


def _hours(*rows):
    return [dict(zip(("solar", "cooling", "other"), r)) for r in rows]


def test_import_quarantines_invalid_rows_and_is_idempotent(conn):
    r = conn.execute("SELECT report FROM import_run WHERE filename='10_energie.csv'").fetchone()["report"]
    assert r["aantallen"]["quarantaine"] == 2
    from boerderijbrein.services.demo import DEMO_DIR
    n = conn.execute("SELECT count(*) AS n FROM energy_hour").fetchone()["n"]
    extra = (DEMO_DIR / "10_energie.csv").read_bytes() + b"\n"
    with db.transaction() as c:
        assert import_file(c, farm_id(c), "10_energie_opnieuw.csv", extra)["report"]["aantallen"].get("nieuw", 0) == 0
        assert c.execute("SELECT count(*) AS n FROM energy_hour").fetchone()["n"] == n


def test_dst_day_has_25_hours_and_missing_hours_are_unknown(conn):
    fid = farm_id(conn)
    dst = energy.day_detail(conn, fid, date(2026, 10, 25), 40)
    assert dst["complete"] and dst["n"] == 25
    gap = energy.day_detail(conn, fid, date(2026, 10, 14), 40)
    assert not gap["complete"] and "totals" not in gap and "niet nul" in gap["reason"]
    days = {d["date"]: d for d in energy.overview(conn, fid, 40)["days"]}
    assert days["2026-10-14"]["solar"] is None


def test_hand_calculated_example():
    # Uur 1: 10 kWh zon, 2 overig -> 8 over, alles in de buffer. Uur 2: 4 kWh koeling, geen zon.
    sim, level = energy.simulate(_hours((10, 0, 2), (0, 4, 0)), 40)
    assert sim[0]["charge"] == pytest.approx(8) and sim[0]["export_new"] == 0 and sim[0]["export_now"] == 8
    assert sim[1]["from_buffer"] == pytest.approx(4)
    assert sim[1]["import_now"] == 4 and sim[1]["import_new"] == pytest.approx(0)
    assert level == pytest.approx(8 * (1 - energy.LOSS_PER_HOUR) - 4 * energy.ICE_FACTOR)   # ijs kost meer stroom


def test_milk_always_fully_cooled_and_balance_closes(conn):
    for buffer in energy.BUFFERS:
        for day in energy._run(conn, farm_id(conn), buffer).values():
            if not day["complete"]:
                continue
            for h in day["hours"]:
                assert h["from_buffer"] + h["direct_new"] == pytest.approx(h["cooling"])        # melk gaat voor
                assert 0 <= h["buffer"] <= buffer + 1e-9 and h["charge"] <= energy.CHARGE_KW
                assert h["import_new"] <= h["import_now"] + 1e-9                                 # laden kost nooit netstroom
                assert h["solar"] + h["import_new"] == pytest.approx(
                    h["other"] + h["direct_new"] + h["charge"] + h["export_new"])
                assert not (h["charge"] > 0 and h["import_new"] > 1e-9)


def test_without_sun_nothing_changes():
    sim, level = energy.simulate(_hours((0, 5, 3), (0, 5, 3)), 60)
    assert level == 0 and all(h["import_new"] == h["import_now"] == 8 for h in sim)


def test_autumn_benefit_shrinks_and_extra_power_is_visible(conn):
    o = energy.overview(conn, farm_id(conn), 40)
    m = {x["month"]: x for x in o["months"]}
    assert m["2026-09"]["import_saved"] / m["2026-09"]["days"] > m["2026-11"]["import_saved"] / m["2026-11"]["days"]
    assert o["total"]["export_less"] > o["total"]["import_saved"]      # omzetting en verlies zijn niet weggepoetst


def test_api_is_read_only_and_farm_bound(client):
    assert client.get("/api/energie?buffer=40", headers=H).status_code == 200
    assert client.get("/api/energie?buffer=41", headers=H).status_code == 400
    assert client.get("/api/energie").status_code == 401
    assert client.get("/api/energie", headers={"X-Gebruiker": "demo-ander-eigenaar"}).status_code == 404
    paths = client.get("/openapi.json").json()["paths"]
    assert all(set(v) == {"get"} for p, v in paths.items() if p.startswith("/api/energie"))      # geen schakelroute
