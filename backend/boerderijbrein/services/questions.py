"""Vaste vragen in het Nederlands met bronweergave en terechte onthouding (eerste stap vóór vrije vragen)."""
from __future__ import annotations

from datetime import date, datetime

from rdflib import URIRef

from .. import timeutil
from ..graph import queries
from ..graph.projection import iri, load_snapshot
from . import dossier

QUESTIONS = [
    {"id": "vervanger_groep", "text": "Wat moet de vervanger over voergroep … weten?", "params": ["groep"]},
    {"id": "groep_op_moment", "text": "In welke voergroep zat koe … op datum …?", "params": ["stalnummer", "datum"]},
    {"id": "geldige_instructies", "text": "Welke werkinstructies zijn geldig op datum …?", "params": ["datum"]},
    {"id": "behandeling", "text": "Welke behandeling heeft koe … gehad?", "params": ["stalnummer"]},
    {"id": "melk_vrij", "text": "Mag de melk van koe … geleverd worden?", "params": ["stalnummer"]},
]


def _abstain(reason: str, needed: list[str]) -> dict:
    return {"answered": False, "answer": "Dit kan ik niet beantwoorden met de gekoppelde gegevens.",
            "reason": reason, "needed": needed, "sources": []}


def _animal_by_stall(conn, farm_id, nr, at):
    return conn.execute("""SELECT a.id, a.display_name FROM animal_identifier i JOIN animal a ON a.id=i.animal_id
                           WHERE i.farm_id=%s AND i.scheme='stalnummer' AND i.value=%s
                           AND (i.valid_from IS NULL OR i.valid_from <= %s) AND (i.valid_to IS NULL OR i.valid_to > %s)""",
                        (farm_id, nr, at, at)).fetchall()


def _parse_date(s: str) -> date:
    return date.fromisoformat(s)


def answer(conn, farm_id: int, qid: str, params: dict) -> dict:
    now = timeutil.now()
    meta, g = load_snapshot(conn, farm_id)
    snap = {"graph_snapshot": meta["version"] if meta else None}
    if qid == "behandeling":
        return {**_abstain("Er is geen behandel- of medicatieregistratie gekoppeld. Ontbrekende registratie betekent "
                           "niet 'geen behandeling'.", ["geautoriseerde behandelregistratie (bron, actualiteit)"]), **snap}
    if qid == "melk_vrij":
        return {**_abstain("Melkvrijgave vereist een geautoriseerde registratie van behandelingen en wachttijden. Die is niet "
                           "gekoppeld; het systeem geeft nooit zelf een vrijgavesignaal.",
                           ["geautoriseerde behandel- en wachttijdregistratie", "beoordeling door verantwoordelijke"]), **snap}
    if g is None:
        return _abstain("De kennisgraaf is nog niet opgebouwd.", ["gegevensimport"])
    if qid == "groep_op_moment":
        d = _parse_date(params["datum"])
        at = timeutil.reference_time(d)
        animals = _animal_by_stall(conn, farm_id, str(params["stalnummer"]), at)
        if len(animals) != 1:
            return {**_abstain(f"Stalnummer {params['stalnummer']} was op {d:%d-%m-%Y} niet eenduidig aan één dier gekoppeld.",
                               ["levensnummer van het bedoelde dier"]), **snap}
        rows = queries.run(g, "groep_van_dier", animal=iri(farm_id, "dier", animals[0]["id"]), at=at)
        if not rows:
            return {**_abstain("Geen geldig groepslidmaatschap geregistreerd op dat moment (onbekend).",
                               ["groepsregistratie voor die periode"]), **snap}
        r = rows[0]
        return {"answered": True, **snap,
                "answer": f"Koe {params['stalnummer']} ({animals[0]['display_name']}) zat op {d:%d-%m-%Y} 12:00 in voergroep "
                          f"{r['code'].title()} (geldig vanaf {r['from'].astimezone(timeutil.FARM_TZ):%d-%m-%Y}"
                          + (f" tot {r['to'].astimezone(timeutil.FARM_TZ):%d-%m-%Y}" if r.get("to") else "") + ").",
                "sources": [{"type": "lidmaatschap", "ref": str(r["mem"])}], "template": "groep_van_dier"}
    if qid == "geldige_instructies":
        d = _parse_date(params["datum"])
        rows = queries.run(g, "geldige_protocollen", at=timeutil.reference_time(d))
        items = sorted(rows, key=lambda r: (r["kind"] == "ervaring", r["code"]))
        lines = [f"{r['title']} v{r['version']} — {'ervaring (niet goedgekeurd)' if r['kind'] == 'ervaring' else 'goedgekeurd door ' + str(r.get('approvedBy') or '—')}"
                 for r in items]
        return {"answered": True, **snap, "answer": "\n".join(lines) or "Geen geldige instructies.",
                "sources": [{"type": "protocol", "ref": str(r["p"])} for r in items], "template": "geldige_protocollen"}
    if qid == "vervanger_groep":
        code = str(params["groep"]).upper()
        grp = conn.execute("SELECT * FROM animal_group WHERE farm_id=%s AND code=%s", (farm_id, code)).fetchone()
        if grp is None:
            return {**_abstain(f"Groep {code} is onbekend.", ["bestaande groepscode"]), **snap}
        members = conn.execute("""SELECT count(*) AS n FROM membership WHERE group_id=%s AND valid_from <= %s
                                  AND (valid_to IS NULL OR valid_to > %s)""", (grp["id"], now, now)).fetchone()["n"]
        sigs = conn.execute("SELECT id, title FROM signal WHERE farm_id=%s AND status='actief' AND subject_key=%s",
                            (farm_id, f"groep:{grp['id']}")).fetchall()
        tasks = conn.execute("""SELECT DISTINCT t.id, t.title, t.status, t.due_date FROM task t JOIN task_animal ta ON ta.task_id=t.id
                                JOIN membership m ON m.animal_id=ta.animal_id AND m.group_id=%s AND m.valid_from <= %s
                                AND (m.valid_to IS NULL OR m.valid_to > %s)
                                WHERE t.farm_id=%s AND t.status IN ('nieuw','gezien','toegewezen','in_uitvoering')""",
                             (grp["id"], now, now, farm_id)).fetchall()
        protos = [r for r in queries.run(g, "geldige_protocollen", at=now) if True]
        approved = [p for p in protos if p["kind"] != "ervaring"]
        exp = [p for p in protos if p["kind"] == "ervaring"]
        parts = [f"Voergroep {code.title()} telt nu {members} dieren (volgens groepsregistratie)."]
        parts += [f"Actief signaal: {s['title']}." for s in sigs]
        parts += [f"Open taak: {t['title']} (status {t['status']}, terugkommoment {t['due_date']})." for t in tasks]
        parts += [f"Geldige instructie: {p['title']} v{p['version']} (goedgekeurd door {p.get('approvedBy')})." for p in approved]
        parts += [f"Ervaring (niet goedgekeurd, als ervaring lezen): {p['title']}." for p in exp]
        return {"answered": True, **snap, "answer": "\n".join(parts),
                "sources": [{"type": "signaal", "ref": f"signal/{s['id']}"} for s in sigs] +
                           [{"type": "taak", "ref": f"task/{t['id']}"} for t in tasks] +
                           [{"type": "protocol", "ref": str(p["p"])} for p in protos],
                "missing": ["Geen bevestigde werkafspraken over voertijden of waterpunten gekoppeld.",
                            "Geen behandelregistratie gekoppeld."]}
    return _abstain("Onbekende vraag.", [])


__all__ = ["QUESTIONS", "answer", "dossier", "datetime", "URIRef"]
