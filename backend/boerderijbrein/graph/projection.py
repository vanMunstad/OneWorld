"""RDF-projectie uit PostgreSQL: deterministisch, herbouwbaar, als genummerde snapshot zichtbaar.

PostgreSQL is de enige bron van waarheid. Deze module schrijft nooit terug naar canonieke tabellen.
"""
from __future__ import annotations

import hashlib
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path

from pyshacl import validate
from rdflib import RDF, RDFS, Graph, Literal, Namespace, URIRef
from rdflib.namespace import XSD

from .. import timeutil

HERE = Path(__file__).parent
NB = Namespace("https://boerderijbrein.invalid/ont#")
PROV = Namespace("http://www.w3.org/ns/prov#")
ID = "https://boerderijbrein.invalid/id/"


def iri(farm_id: int, kind: str, rec_id) -> URIRef:
    return URIRef(f"{ID}{farm_id}/{kind}/{rec_id}")


def dt(v: datetime) -> Literal:
    return Literal(v.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), datatype=XSD.dateTime)


def d(v: date) -> Literal:
    return Literal(v.isoformat(), datatype=XSD.date)


@lru_cache(maxsize=1)
def shapes_graph() -> Graph:
    return Graph().parse(HERE / "shapes.ttl")


@lru_cache(maxsize=1)
def ontology_graph() -> Graph:
    return Graph().parse(HERE / "ontology.ttl")


def build_graph(conn, farm_id: int) -> tuple[Graph, datetime | None]:
    g = Graph()
    g.bind("nb", NB)
    g.bind("prov", PROV)
    add = g.add
    cutoff: list[datetime] = []
    F = lambda kind, i: iri(farm_id, kind, i)  # noqa: E731
    farm = F("bedrijf", farm_id)
    add((farm, RDF.type, NB.Farm))

    for s in conn.execute("SELECT * FROM source WHERE farm_id=%s ORDER BY id", (farm_id,)):
        n = F("bron", s["id"])
        add((n, RDF.type, NB.Source)); add((n, NB.code, Literal(s["code"]))); add((n, RDFS.label, Literal(s["name"])))
        add((n, NB.supportStatus, Literal(s["support_status"])))
    for r in conn.execute("SELECT * FROM raw_delivery WHERE farm_id=%s ORDER BY id", (farm_id,)):
        n = F("levering", r["id"])
        add((n, RDF.type, NB.Delivery)); add((n, NB.fromSource, F("bron", r["source_id"])))
        add((n, NB.sha256, Literal(r["sha256"]))); add((n, NB.receivedAt, dt(r["received_at"])))
        add((n, NB.recordId, Literal(f"raw_delivery/{r['id']}"))); add((n, RDFS.label, Literal(r["filename"])))
    for r in conn.execute("SELECT * FROM app_user WHERE farm_id=%s ORDER BY id", (farm_id,)):
        n = F("gebruiker", r["id"])
        add((n, RDF.type, NB.User)); add((n, RDFS.label, Literal(r["name"])))
    for a in conn.execute("SELECT * FROM animal WHERE farm_id=%s ORDER BY id", (farm_id,)):
        n = F("dier", a["id"])
        add((n, RDF.type, NB.Animal)); add((n, NB.internalKey, Literal(a["internal_key"])))
        add((n, NB.recordId, Literal(f"animal/{a['id']}"))); add((n, NB.onFarm, farm))
        if a["display_name"]:
            add((n, RDFS.label, Literal(a["display_name"])))
    for r in conn.execute("SELECT * FROM animal_identifier WHERE farm_id=%s ORDER BY id", (farm_id,)):
        n = F("identifier", r["id"])
        add((n, RDF.type, NB.AnimalIdentifier)); add((n, NB.identifies, F("dier", r["animal_id"])))
        add((n, NB.scheme, Literal(r["scheme"]))); add((n, NB.value, Literal(r["value"])))
        if r["valid_from"]:
            add((n, NB.validFrom, dt(r["valid_from"])))
        if r["valid_to"]:
            add((n, NB.validTo, dt(r["valid_to"])))
        if r["delivery_id"]:
            add((n, NB.derivedFromDelivery, F("levering", r["delivery_id"])))
    for r in conn.execute("SELECT * FROM animal_group WHERE farm_id=%s ORDER BY id", (farm_id,)):
        n = F("groep", r["id"])
        add((n, RDF.type, NB.AnimalGroup)); add((n, NB.code, Literal(r["code"])))
        add((n, NB.groupPurpose, Literal(r["purpose"]))); add((n, RDFS.label, Literal(r["name"])))
        add((n, NB.recordId, Literal(f"animal_group/{r['id']}")))
    for r in conn.execute("SELECT * FROM membership WHERE farm_id=%s ORDER BY id", (farm_id,)):
        n = F("lidmaatschap", r["id"])
        add((n, RDF.type, NB.Membership)); add((n, NB.member, F("dier", r["animal_id"])))
        add((n, NB.inGroup, F("groep", r["group_id"]))); add((n, NB.validFrom, dt(r["valid_from"])))
        if r["valid_to"]:
            add((n, NB.validTo, dt(r["valid_to"])))
        add((n, NB.recordedAt, dt(r["recorded_at"]))); add((n, NB.recordId, Literal(f"membership/{r['id']}")))
        if r["delivery_id"]:
            add((n, NB.derivedFromDelivery, F("levering", r["delivery_id"])))
        cutoff.append(r["recorded_at"])
    for r in conn.execute("SELECT * FROM ration_version WHERE farm_id=%s ORDER BY id", (farm_id,)):
        n = F("rantsoen", r["id"])
        add((n, RDF.type, NB.RationVersion)); add((n, NB.code, Literal(r["code"]))); add((n, NB.version, Literal(r["version"])))
        if r["description"]:
            add((n, RDFS.label, Literal(r["description"])))
    for r in conn.execute("SELECT * FROM ration_offer WHERE farm_id=%s ORDER BY id", (farm_id,)):
        n = F("rantsoenaanbod", r["id"])
        add((n, RDF.type, NB.RationOffer)); add((n, NB.offeredTo, F("groep", r["group_id"])))
        add((n, NB.ofRation, F("rantsoen", r["ration_version_id"]))); add((n, NB.validFrom, dt(r["valid_from"])))
        if r["valid_to"]:
            add((n, NB.validTo, dt(r["valid_to"])))
        add((n, NB.recordedAt, dt(r["recorded_at"]))); add((n, NB.recordId, Literal(f"ration_offer/{r['id']}")))
        if r["delivery_id"]:
            add((n, NB.derivedFromDelivery, F("levering", r["delivery_id"])))
        cutoff.append(r["recorded_at"])
    for r in conn.execute("SELECT * FROM device WHERE farm_id=%s ORDER BY id", (farm_id,)):
        n = F("apparaat", r["id"])
        add((n, RDF.type, NB.Device)); add((n, NB.code, Literal(r["code"]))); add((n, NB.fromSource, F("bron", r["source_id"])))
    for r in conn.execute("SELECT * FROM farm_event WHERE farm_id=%s ORDER BY id", (farm_id,)):
        n = F("gebeurtenis", r["id"])
        add((n, RDF.type, NB.FarmEvent)); add((n, NB.aboutAnimal, F("dier", r["animal_id"])))
        add((n, NB.eventKind, Literal(r["kind"]))); add((n, NB.eventTime, dt(r["event_time"])))
        add((n, NB.recordedAt, dt(r["recorded_at"]))); add((n, NB.fromSource, F("bron", r["source_id"])))
        add((n, NB.recordId, Literal(f"farm_event/{r['id']}")))
        if r["delivery_id"]:
            add((n, NB.derivedFromDelivery, F("levering", r["delivery_id"])))
        if r["superseded_by"]:
            add((n, NB.supersededBy, F("gebeurtenis", r["superseded_by"])))
        cutoff.append(r["recorded_at"])
    for r in conn.execute("SELECT * FROM observation_window WHERE farm_id=%s ORDER BY id", (farm_id,)):
        n = F("venster", r["id"])
        add((n, RDF.type, NB.ObservationWindow)); add((n, NB.aboutAnimal, F("dier", r["animal_id"])))
        add((n, NB.metric, Literal(r["metric"]))); add((n, NB.analysisDate, d(r["analysis_date"])))
        add((n, NB.calcId, Literal(r["calc_id"]))); add((n, NB.coverageStatus, Literal(r["coverage_status"])))
        add((n, NB.recordId, Literal(f"observation_window/{r['id']}")))
        if r["coverage_reason"]:
            add((n, NB.coverageReason, Literal(r["coverage_reason"])))
        if r["deviating"] is not None:
            add((n, NB.deviating, Literal(bool(r["deviating"]))))
        if r["ratio"] is not None:
            add((n, NB.ratio, Literal(r["ratio"], datatype=XSD.decimal)))
        for did in r["delivery_ids"]:
            add((n, NB.derivedFromDelivery, F("levering", did)))
        for dev in r["device_ids"]:
            add((n, NB.usedDevice, F("apparaat", dev)))
    for r in conn.execute("SELECT * FROM signal WHERE farm_id=%s ORDER BY id", (farm_id,)):
        n = F("signaal", r["id"])
        add((n, RDF.type, NB.Signal)); add((n, NB.ruleId, Literal(r["rule_id"]))); add((n, NB.ruleVersion, Literal(r["rule_version"])))
        add((n, NB.status, Literal(r["status"]))); add((n, NB.urgency, Literal(r["urgency"])))
        add((n, NB.analysisDate, d(r["reference_date"]))); add((n, NB.recordId, Literal(f"signal/{r['id']}")))
        add((n, RDFS.label, Literal(r["title"])))
        kind, _, key = r["subject_key"].partition(":")
        if kind == "groep":
            add((n, NB.concernsGroup, F("groep", key)))
        elif kind == "dier":
            add((n, NB.concernsAnimal, F("dier", key)))
    table_kind = {"membership": "lidmaatschap", "ration_offer": "rantsoenaanbod", "observation_window": "venster",
                  "raw_delivery": "levering", "farm_event": "gebeurtenis"}
    for e in conn.execute("""SELECT e.* FROM evidence e JOIN signal s ON s.id=e.signal_id
                             WHERE e.farm_id=%s AND e.revision=(SELECT max(revision) FROM signal_revision WHERE signal_id=s.id)
                             ORDER BY e.id""", (farm_id,)):
        if e["ref_table"] in table_kind:
            add((F("signaal", e["signal_id"]), NB.hasEvidence, F(table_kind[e["ref_table"]], e["ref_id"])))
    for p in conn.execute("SELECT * FROM protocol WHERE farm_id=%s ORDER BY id", (farm_id,)):
        n = F("protocol", p["id"])
        add((n, RDF.type, NB.Protocol)); add((n, NB.code, Literal(p["code"]))); add((n, NB.version, Literal(p["version"])))
        add((n, NB.protocolKind, Literal(p["kind"]))); add((n, RDFS.label, Literal(p["title"])))
        add((n, NB.validFrom, dt(timeutil.day_start_utc(p["valid_from"]))))
        if p["valid_to"]:
            add((n, NB.validTo, dt(timeutil.day_start_utc(p["valid_to"]))))
        if p["approved_by"]:
            add((n, NB.approvedBy, Literal(p["approved_by"])))
        add((n, NB.scope, Literal(p["scope"]))); add((n, NB.recordId, Literal(f"protocol/{p['id']}")))
    for t in conn.execute("SELECT * FROM task WHERE farm_id=%s ORDER BY id", (farm_id,)):
        n = F("taak", t["id"])
        add((n, RDF.type, NB.Task)); add((n, NB.status, Literal(t["status"]))); add((n, RDFS.label, Literal(t["title"])))
        add((n, NB.recordId, Literal(f"task/{t['id']}")))
        if t["signal_id"]:
            add((n, NB.forSignal, F("signaal", t["signal_id"])))
        if t["owner_user_id"]:
            add((n, NB.assignedTo, F("gebruiker", t["owner_user_id"])))
        if t["due_date"]:
            add((n, NB.dueDate, d(t["due_date"])))
        if t["protocol_id"]:
            add((n, NB.followsProtocol, F("protocol", t["protocol_id"])))
    for r in conn.execute("SELECT task_id, animal_id FROM task_animal ta JOIN task t ON t.id=ta.task_id WHERE t.farm_id=%s ORDER BY 1,2", (farm_id,)):
        add((F("taak", r["task_id"]), NB.concernsAnimal, F("dier", r["animal_id"])))
    for o in conn.execute("SELECT * FROM outcome WHERE farm_id=%s ORDER BY id", (farm_id,)):
        n = F("uitkomst", o["id"])
        add((n, RDF.type, NB.Outcome)); add((n, NB.ofTask, F("taak", o["task_id"]))); add((n, NB.text, Literal(o["text"])))
        add((n, NB.eventTime, dt(o["observed_at"]))); add((n, PROV.wasAttributedTo, F("gebruiker", o["recorded_by"])))
        add((n, NB.recordId, Literal(f"outcome/{o['id']}")))
    return g, (max(cutoff) if cutoff else None)


def content_hash(g: Graph) -> str:
    lines = sorted(line for line in g.serialize(format="nt").splitlines() if line.strip())
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


def shacl_check(g: Graph) -> tuple[bool, str]:
    conforms, _, text = validate(g, shacl_graph=shapes_graph(), inference="none", advanced=True, allow_warnings=True)
    return bool(conforms), text


def write_snapshot(conn, farm_id: int, checkpoint_job_id: int) -> dict:
    g, cutoff = build_graph(conn, farm_id)
    conforms, report = shacl_check(g)
    version = conn.execute("SELECT coalesce(max(version),0)+1 AS v FROM graph_snapshot WHERE farm_id=%s", (farm_id,)).fetchone()["v"]
    h = content_hash(g)
    conn.execute("""INSERT INTO graph_snapshot (farm_id, version, checkpoint_job_id, data_cutoff, created_at, triple_count,
                    content_hash, shacl_conforms, shacl_report, turtle) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                 (farm_id, version, checkpoint_job_id, cutoff, timeutil.now(), len(g), h, conforms,
                  None if conforms else report[:20000], g.serialize(format="turtle")))
    return {"version": version, "triples": len(g), "conforms": conforms, "hash": h}


_cache: dict[tuple[int, int, str], Graph] = {}


def load_snapshot(conn, farm_id: int, version: int | None = None) -> tuple[dict | None, Graph | None]:
    """Laad één complete snapshotversie (nooit gemengde versies binnen één conclusie)."""
    if version is None:
        meta = conn.execute("""SELECT id, version, checkpoint_job_id, data_cutoff, created_at, triple_count, content_hash,
                               shacl_conforms FROM graph_snapshot WHERE farm_id=%s ORDER BY version DESC LIMIT 1""", (farm_id,)).fetchone()
    else:
        meta = conn.execute("""SELECT id, version, checkpoint_job_id, data_cutoff, created_at, triple_count, content_hash,
                               shacl_conforms FROM graph_snapshot WHERE farm_id=%s AND version=%s""", (farm_id, version)).fetchone()
    if meta is None:
        return None, None
    key = (farm_id, meta["version"], meta["content_hash"])   # hash: veilig na herladen/reset
    if key not in _cache:
        ttl = conn.execute("SELECT turtle FROM graph_snapshot WHERE id=%s", (meta["id"],)).fetchone()["turtle"]
        if len(_cache) > 4:
            _cache.clear()
        _cache[key] = Graph().parse(data=ttl, format="turtle")
    return meta, _cache[key]
