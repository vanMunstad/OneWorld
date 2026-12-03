"""Kennisgraaf: SHACL, herbouw, checkpoint/achterstand, begrensde querytemplates."""
import pytest
from rdflib import Graph, Literal, URIRef
from rdflib.namespace import RDF, XSD

from boerderijbrein import db, jobs, worker
from boerderijbrein.services import today
from boerderijbrein.analysis.signals import GraphBehind, run_analysis
from boerderijbrein.graph import queries
from boerderijbrein.graph.projection import NB, build_graph, content_hash, shacl_check

from .conftest import farm_id


def test_snapshot_conforms_to_shacl(conn):
    snap = conn.execute("SELECT * FROM graph_snapshot WHERE farm_id=%s ORDER BY version DESC LIMIT 1", (farm_id(conn),)).fetchone()
    assert snap["shacl_conforms"] is True and snap["triple_count"] > 1000


def test_shacl_finds_deliberately_invalid_example():
    g = Graph()
    m, a, grp = URIRef("https://boerderijbrein.invalid/id/9/lidmaatschap/1"), URIRef("https://boerderijbrein.invalid/id/9/dier/1"), URIRef("https://boerderijbrein.invalid/id/9/groep/1")
    g.add((a, RDF.type, NB.Animal)); g.add((a, NB.internalKey, Literal("x"))); g.add((a, NB.recordId, Literal("animal/1")))
    g.add((grp, RDF.type, NB.AnimalGroup))
    g.add((m, RDF.type, NB.Membership)); g.add((m, NB.member, a)); g.add((m, NB.inGroup, grp))
    g.add((m, NB.validFrom, Literal("2026-11-10T00:00:00Z", datatype=XSD.dateTime)))
    g.add((m, NB.validTo, Literal("2026-11-01T00:00:00Z", datatype=XSD.dateTime)))   # eind vóór begin
    g.add((m, NB.recordedAt, Literal("2026-11-10T00:00:00Z", datatype=XSD.dateTime)))
    # geen derivedFromDelivery: herkomst ontbreekt
    w = URIRef("https://boerderijbrein.invalid/id/9/venster/1")
    g.add((w, RDF.type, NB.ObservationWindow)); g.add((w, NB.aboutAnimal, a)); g.add((w, NB.calcId, Literal("c")))
    g.add((w, NB.analysisDate, Literal("2026-11-29", datatype=XSD.date)))
    g.add((w, NB.coverageStatus, Literal("onvoldoende"))); g.add((w, NB.deviating, Literal(False)))   # onbekend als nee
    ok, report = shacl_check(g)
    assert not ok
    assert "validFrom ontbreekt of ligt niet vóór validTo" in report
    assert "Lidmaatschap zonder bronlevering" in report
    assert "onvoldoende" in report or "onbekend mag geen ja/nee worden" in report


def test_rebuild_is_reproducible(conn):
    fid = farm_id(conn)
    g1, _ = build_graph(conn, fid)
    g2, _ = build_graph(conn, fid)
    assert content_hash(g1) == content_hash(g2)
    latest = conn.execute("SELECT content_hash FROM graph_snapshot WHERE farm_id=%s ORDER BY version DESC LIMIT 1", (fid,)).fetchone()
    assert latest["content_hash"] == content_hash(g1)


def test_analysis_refuses_stale_snapshot(conn):
    """Herberekening klaar, graaf nog niet bijgewerkt: geen conclusie op een gemengde/oude versie."""
    fid = farm_id(conn)
    with db.transaction() as c:
        jobs.enqueue(c, fid, "recompute", {"reason": "test achterstand"})
    worker.process_one()                      # alleen de herberekening; projectie staat nog in de wachtrij
    c2 = db.connect()
    try:
        status = today.graph_status(c2, fid)
        assert status["pending_jobs"] >= 1 and status["behind"] is True
        with pytest.raises(GraphBehind):
            run_analysis(c2, fid)
    finally:
        c2.rollback()
        c2.close()
    worker.run_until_idle()                   # daarna weer bij
    c3 = db.connect()
    assert today.graph_status(c3, fid)["pending_jobs"] == 0
    c3.close()


def test_query_templates_reject_unbounded_parameters(conn):
    g = Graph()
    with pytest.raises(TypeError):
        queries.run(g, "groep_van_dier", animal=URIRef("http://evil.example/x"), at=None)
    with pytest.raises(TypeError):
        queries.run(g, "geldige_protocollen", at="2026-01-01")   # geen tijdzonebewust tijdstip
    with pytest.raises(TypeError):
        queries.run(g, "geldige_protocollen")                    # ontbrekende parameter
