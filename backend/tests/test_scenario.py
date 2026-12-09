"""Kernscenario §7: groepssignaal via de kennisgraaf, noemers, uitsluitingen, individuele regel."""
from datetime import date

from boerderijbrein.graph import queries
from boerderijbrein.graph.projection import iri, load_snapshot
from boerderijbrein.seed import scenario as S
from boerderijbrein import timeutil

from .conftest import animal_by_lev, farm_id


def _signal(conn, fid, title_part):
    return conn.execute("SELECT * FROM signal WHERE farm_id=%s AND title LIKE %s", (fid, f"%{title_part}%")).fetchone()


def test_group_signal_counts_and_denominators(conn):
    fid = farm_id(conn)
    s = _signal(conn, fid, "voergroep Noord")
    assert s is not None and s["status"] == "actief"
    a = s["analysis"]
    assert a["analysis_date"] == S.EXPECTED["analysis_date"]
    assert a["counts"]["deviating"] == S.EXPECTED["noord_deviating"]
    assert a["counts"]["comparable"] == S.EXPECTED["noord_comparable"]
    assert a["counts"]["outside_deviating"] == S.EXPECTED["outside_deviating"]
    assert a["counts"]["outside_comparable"] == S.EXPECTED["outside_comparable"]
    assert a["excluded_total"] == S.EXPECTED["excluded"]
    assert a["percentages"] == {"in_group": "30%", "outside": "3%"}
    expected_ids = sorted(animal_by_lev(conn, S.lev(k)) for k in S.NOORD_DEVIATORS)
    assert a["deviating_animals"] == expected_ids
    txt = a["explanation"]["text"]
    assert "12 van de 40" in txt and "2 van de 68" in txt and "geen bewezen oorzaak" in txt


def test_group_signal_uses_graph_with_valid_intervals_and_sources(conn):
    fid = farm_id(conn)
    s = _signal(conn, fid, "voergroep Noord")
    rev = conn.execute("SELECT max(revision) r FROM signal_revision WHERE signal_id=%s", (s["id"],)).fetchone()["r"]
    ev = conn.execute("SELECT * FROM evidence WHERE signal_id=%s AND revision=%s", (s["id"], rev)).fetchall()
    kinds = {e["kind"] for e in ev}
    assert {"graafvraag", "venster", "lidmaatschap", "rantsoen", "berekening"} <= kinds
    assert any(e["kind"] == "graafvraag" and e["ref_id"] == s["graph_snapshot_version"] for e in ev)
    ref = timeutil.reference_time(date.fromisoformat(s["analysis"]["analysis_date"]))
    mems = [e["ref_id"] for e in ev if e["kind"] == "lidmaatschap"]
    assert len(mems) == 40
    for m in conn.execute("SELECT * FROM membership WHERE id = ANY(%s)", (mems,)):
        assert m["valid_from"] <= ref and (m["valid_to"] is None or m["valid_to"] > ref)
        assert m["delivery_id"] is not None   # bronverwijzing
    # De groepswisselaar (Zuid -> Noord op dag 70) telt in Noord met het NIEUWE lidmaatschap
    mover = animal_by_lev(conn, S.lev(S.GROUP_MOVER))
    mem_mover = conn.execute("SELECT * FROM membership WHERE id = ANY(%s) AND animal_id=%s", (mems, mover)).fetchone()
    assert mem_mover["source_record_id"].endswith("-2")
    # Voorafgaande rantsoenwijziging, op tijd geregistreerd
    ch = s["analysis"]["context"]["preceding_changes"]
    assert len(ch) == 1 and ch[0]["ration"] == "RANTSOEN-N versie 2" and ch[0]["known_before_signal"] is True


def test_graph_competency_group_at_time(conn):
    fid = farm_id(conn)
    meta, g = load_snapshot(conn, fid)
    mover = animal_by_lev(conn, S.lev(S.GROUP_MOVER))
    before = queries.run(g, "groep_van_dier", animal=iri(fid, "dier", mover), at=timeutil.reference_time(S.d(60)))
    after = queries.run(g, "groep_van_dier", animal=iri(fid, "dier", mover), at=timeutil.reference_time(S.d(80)))
    assert [r["code"] for r in before] == ["ZUID"]
    assert [r["code"] for r in after] == ["NOORD"]


def test_excluded_animals_have_reasons_and_unknown_deviation(conn):
    fid = farm_id(conn)
    rows = conn.execute("""SELECT * FROM observation_window WHERE farm_id=%s AND metric='melk_massa_kg' AND analysis_date=%s
                           AND coverage_status<>'voldoende'""", (fid, date.fromisoformat(S.EXPECTED["analysis_date"]))).fetchall()
    assert len(rows) == 12
    assert all(r["deviating"] is None and r["coverage_reason"] for r in rows)
    liter = {animal_by_lev(conn, S.lev(k)) for k in S.LITER_ONLY}
    assert {r["animal_id"] for r in rows if r["coverage_status"] == "onvergelijkbaar"} == liter
    fresh = {animal_by_lev(conn, S.lev(k)) for k in S.FRESH}
    assert {r["animal_id"] for r in rows if r["coverage_status"] == "onvoldoende"} == fresh


def test_individual_signal_combines_two_sources(conn):
    fid = farm_id(conn)
    aid = animal_by_lev(conn, S.lev(S.INDIVIDUAL))
    s = conn.execute("SELECT * FROM signal WHERE farm_id=%s AND subject_key=%s", (fid, f"dier:{aid}")).fetchone()
    assert s and s["status"] == "actief" and s["urgency"] == "urgent"
    assert s["analysis"]["milk_ratio"] <= 0.85 and s["analysis"]["rumination_ratio"] <= 0.80
    # Alleen-melk-afwijker krijgt geen individueel signaal
    other = animal_by_lev(conn, S.lev(S.MIDDEN_DEVIATOR))
    assert conn.execute("SELECT 1 FROM signal WHERE subject_key=%s", (f"dier:{other}",)).fetchone() is None
    # Koe 381 is het hergebruikte stalnummer: titel gebruikt het nummer dat nu geldt
    assert "381" in s["title"]


def test_counterexample_signal_present_before_supplement(conn):
    s = _signal(conn, farm_id(conn), "voergroep Midden")
    assert s["status"] == "actief"   # schijnbaar inhoudelijk signaal (wordt in test_counterexample ingetrokken)


def test_dossier_shows_latest_window_per_metric(conn):
    """Herkauwen loopt een dag achter op melk; het dossier moet toch beide vensters tonen."""
    from boerderijbrein.services import dossier
    fid = farm_id(conn)
    aid = animal_by_lev(conn, S.lev(S.INDIVIDUAL))
    d = dossier.detail(conn, fid, aid)
    by_metric = {w["metric"]: w for w in d["windows"]}
    assert {"melk_massa_kg", "herkauwen_min_dag"} <= set(by_metric)
    assert by_metric["herkauwen_min_dag"]["analysis_date"] < by_metric["melk_massa_kg"]["analysis_date"]
    assert by_metric["herkauwen_min_dag"]["ratio"] is not None
