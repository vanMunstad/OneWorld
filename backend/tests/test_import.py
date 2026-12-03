"""Import: idempotentie, duplicaten, identiteit, hergebruikt stalnummer, eenheden, quarantaine, correcties, conflicten."""
from datetime import date, datetime, timezone

import pytest

from boerderijbrein import db
from boerderijbrein.importer.pipeline import ImportRejected, import_file
from boerderijbrein.seed import scenario as S
from boerderijbrein.services import dossier
from boerderijbrein.services.demo import DEMO_DIR
from boerderijbrein.services.setup import ensure_farm

from .conftest import animal_by_lev, farm_id


def _counts(conn, fid):
    return {t: conn.execute(f"SELECT count(*) n FROM {t} WHERE farm_id=%s", (fid,)).fetchone()["n"]
            for t in ("animal", "observation", "membership", "farm_event", "task", "ration_offer")}


def test_same_file_twice_creates_no_duplicates(conn):
    fid = farm_id(conn)
    before = _counts(conn, fid)
    for name in ("01_stallijst.csv", "02_groepen.csv", "05_melkingen.csv"):
        with db.transaction() as c:
            res = import_file(c, fid, name, (DEMO_DIR / name).read_bytes())
        assert res["status"] == "al_geimporteerd"
    assert _counts(conn, fid) == before


def test_overlapping_records_in_new_file_are_duplicates_not_new(conn):
    fid = farm_id(conn)
    # Andere bytes (andere hash), maar dezelfde records: per record idempotent
    content = (DEMO_DIR / "02_groepen.csv").read_bytes() + b"\n"
    before = _counts(conn, fid)
    with db.transaction() as c:
        res = import_file(c, fid, "02_groepen_kopie.csv", content)
    assert res["report"]["aantallen"]["dubbel"] == 122 and res["report"]["aantallen"].get("nieuw", 0) == 0
    assert _counts(conn, fid) == before


def test_reused_stall_number_links_by_validity(conn):
    fid = farm_id(conn)
    a_old, a_new = animal_by_lev(conn, S.lev(S.DEPARTED)), animal_by_lev(conn, S.lev(S.STALL_REUSER))
    old_obs = conn.execute("SELECT animal_id, min(business_date) f, max(business_date) t FROM observation WHERE source_record_id LIKE %s GROUP BY 1",
                           (f"M-{S.DEPARTED:05d}-%",)).fetchall()
    assert [r["animal_id"] for r in old_obs] == [a_old] and old_obs[0]["t"] < S.d(20)
    new381 = conn.execute("""SELECT DISTINCT animal_id FROM observation o WHERE farm_id=%s AND metric='melk_massa_kg'
                             AND business_date >= %s AND source_record_id LIKE %s""", (fid, S.d(25), f"M-{S.STALL_REUSER:05d}-%")).fetchall()
    assert [r["animal_id"] for r in new381] == [a_new]


def test_uncertain_identity_goes_to_quarantine_not_guessed(conn):
    fid = farm_id(conn)
    q = conn.execute("""SELECT q.reason, q.raw FROM quarantine_row q JOIN import_run r ON r.id=q.import_run_id
                        WHERE q.farm_id=%s AND r.filename='05_melkingen.csv'""", (fid,)).fetchall()
    ids = {row["raw"]["melking_id"]: row["reason"] for row in q}
    assert set(ids) == {"M-X-1", "M-X-2", "M-X-3", "M-X-4"}
    assert "geen geldige koppeling" in ids["M-X-2"]       # 381 in de tussenperiode
    assert "geen getal" in ids["M-X-4"]
    assert conn.execute("SELECT count(*) n FROM observation WHERE source_record_id LIKE 'M-X-%%'").fetchone()["n"] == 0


def test_units_not_converted_or_mixed(conn):
    fid = farm_id(conn)
    for k in S.LITER_ONLY:
        aid = animal_by_lev(conn, S.lev(k))
        units = {r["metric"] for r in conn.execute("SELECT DISTINCT metric FROM observation WHERE animal_id=%s AND metric LIKE 'melk%%'", (aid,))}
        assert units == {"melk_volume_l"}
    row = conn.execute("SELECT value_raw, unit_raw, unit FROM observation WHERE metric='melk_volume_l' LIMIT 1").fetchone()
    assert row["unit_raw"] == "L" and row["unit"] == "L"


def test_late_correction_respects_known_at(conn):
    fid = farm_id(conn)
    aid = animal_by_lev(conn, S.lev(S.LATE_CORRECTION_ANIMAL))
    then = dossier.detail(conn, fid, aid, known_at=datetime(2026, 11, 1, 12, tzinfo=timezone.utc))
    now = dossier.detail(conn, fid, aid)
    assert then["lactation"]["calving_date"] == S.d(41).isoformat()     # toen bekend: 12-10
    assert now["lactation"]["calving_date"] == S.d(39).isoformat()      # gecorrigeerd: 10-10
    hist = [e for e in now["events"] if e["kind"] == "afkalven"]
    assert len(hist) == 2 and sum(1 for e in hist if not e["current"]) == 1   # oude versie bewaard
    before = dossier.detail(conn, fid, aid, known_at=datetime(2026, 10, 11, 12, tzinfo=timezone.utc))
    assert before["lactation"]["status"] == "onbekend"                  # nog niets geregistreerd


def test_conflicting_sources_visible_and_agreement_shows_both(conn):
    fid = farm_id(conn)
    d = dossier.detail(conn, fid, animal_by_lev(conn, S.lev(S.CONFLICT_ANIMAL)))
    assert d["lactation"]["status"] == "conflict" and "days_in_milk" not in d["lactation"]
    assert sorted(d["lactation"]["sources"]) == ["MGMT", "SENS"]
    ok = dossier.detail(conn, fid, animal_by_lev(conn, S.lev(S.FRESH[0])))
    assert ok["lactation"]["status"] == "bekend" and len(ok["lactation"]["sources"]) == 2


def test_incomplete_day_never_analysed(conn):
    fid = farm_id(conn)
    assert conn.execute("SELECT count(*) n FROM observation_window WHERE farm_id=%s AND analysis_date >= %s",
                        (fid, S.PARTIAL_DAY)).fetchone()["n"] == 0
    assert conn.execute("SELECT count(*) n FROM observation WHERE farm_id=%s AND business_date=%s", (fid, S.PARTIAL_DAY)).fetchone()["n"] > 0
    d = dossier.detail(conn, fid, animal_by_lev(conn, S.lev(1)))
    last = d["series"]["melk_massa_kg"][-1]
    assert last["date"] == S.PARTIAL_DAY.isoformat() and last["complete"] is False


def test_rejected_files_have_clear_reasons(demo_loaded):
    with db.transaction() as c:
        fid = ensure_farm(c, "TEST-REJ", "Testbedrijf", users=[])
        with pytest.raises(ImportRejected, match="profiel"):
            import_file(c, fid, "x.csv", b"a;b\n1;2\n")
        with pytest.raises(ImportRejected, match="alleen"):
            import_file(c, fid, "x.pdf", b"%PDF")


def test_ambiguous_local_time_row_quarantined(demo_loaded):
    with db.transaction() as c:
        fid = ensure_farm(c, "TEST-DST", "Testbedrijf DST", users=[])
        import_file(c, fid, "s.csv", b"levensnummer;diernr;diernr_vanaf\nT-1;7;2026-01-01\n")
        res = import_file(c, fid, "m.csv", "melking_id;diernr;tijdstip;melk;eenheid\nA;7;2026-10-25 02:30;10,0;kg\nB;7;2026-10-25 05:00;10,0;kg\n".encode())
    assert res["report"]["aantallen"]["quarantaine"] == 1 and res["report"]["aantallen"]["nieuw"] == 1
    assert "dubbelzinnig" in res["report"]["quarantaine_voorbeelden"][0]["reden"]


def test_overlapping_stall_number_for_other_animal_refused(demo_loaded):
    with db.transaction() as c:
        fid = ensure_farm(c, "TEST-ALIAS", "Testbedrijf alias", users=[])
        res = import_file(c, fid, "s.csv", b"levensnummer;diernr;diernr_vanaf;diernr_tot\nT-1;5;2026-01-01;\nT-2;5;2026-03-01;\n")
    assert res["report"]["aantallen"]["quarantaine"] == 1
    assert "overlapt" in res["report"]["quarantaine_voorbeelden"][0]["reden"]


def test_correction_keeps_history(demo_loaded):
    with db.transaction() as c:
        fid = ensure_farm(c, "TEST-CORR", "Testbedrijf correctie", users=[])
        import_file(c, fid, "s.csv", b"levensnummer;diernr;diernr_vanaf\nT-1;7;2026-01-01\n")
        import_file(c, fid, "m1.csv", b"melking_id;diernr;tijdstip;melk;eenheid\nA;7;2026-06-01T05:00:00+02:00;10,0;kg\n")
        res = import_file(c, fid, "m2.csv", b"melking_id;diernr;tijdstip;melk;eenheid\nA;7;2026-06-01T05:00:00+02:00;11,5;kg\n")
        rows = c.execute("SELECT value, superseded_at, superseded_by FROM observation WHERE farm_id=%s ORDER BY id", (fid,)).fetchall()
    assert res["report"]["aantallen"]["correctie"] == 1
    assert len(rows) == 2 and rows[0]["superseded_at"] is not None and rows[0]["superseded_by"] is not None
    assert float(rows[1]["value"]) == 11.5 and rows[1]["superseded_at"] is None


def test_unknown_unit_quarantined(demo_loaded):
    with db.transaction() as c:
        fid = ensure_farm(c, "TEST-UNIT", "Testbedrijf eenheid", users=[])
        import_file(c, fid, "s.csv", b"levensnummer;diernr;diernr_vanaf\nT-1;7;2026-01-01\n")
        res = import_file(c, fid, "m.csv", b"melking_id;diernr;tijdstip;melk;eenheid\nA;7;2026-06-01T05:00:00+02:00;10,0;lb\n")
    assert res["report"]["aantallen"]["quarantaine"] == 1


__all__ = ["date"]
