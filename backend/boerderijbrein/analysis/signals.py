"""Signalen: groepsafwijking (via de kennisgraaf) en individuele combinatieregel.

- Tellingen en percentages berekent de programmatuur; nooit een taalmodel.
- Een verband is geen oorzaak: de uitleg noemt alternatieve verklaringen en ontbrekende gegevens.
- Signalen worden bijgewerkt (revisie) of ingetrokken met behoud van historie.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import date, timedelta

from rdflib import URIRef

from .. import timeutil
from ..graph import queries
from ..graph.projection import load_snapshot
from .rules import GROUP_RULE, INDIVIDUAL_RULE, METRICS, WINDOW_CALC


class GraphBehind(RuntimeError):
    """De graafprojectie loopt achter op de berekening; conclusie wordt uitgesteld."""


def _rec_id(rec: str) -> int:
    return int(str(rec).rsplit("/", 1)[1])


def _pct(a: int, b: int) -> str:
    return f"{round(100 * a / b)}%" if b else "n.v.t."


def _fmt(d: date) -> str:
    return f"{d:%d-%m-%Y}"


# ------------------------------------------------------------------ groepsanalyse

def analyze_group_date(g, farm_id: int, d: date) -> dict:
    ref = timeutil.reference_time(d)
    rows = queries.run(g, "vensters_met_groep", d=d, ref=ref, metric=GROUP_RULE["metric"])
    per_animal: dict[str, dict] = {}
    for r in rows:
        a = per_animal.setdefault(str(r["animal"]), {**r, "groups": []})
        if r.get("group") is not None:
            a["groups"].append((r["groupCode"], str(r["group"]), r["memRec"]))
    groups = defaultdict(lambda: {"deviating": [], "comparable": [], "excluded": [], "iri": None, "memberships": []})
    no_group = []
    for a in per_animal.values():
        if len(a["groups"]) != 1:
            no_group.append(a)   # onbekende of dubbelzinnige groep: niet raden
            continue
        code, giri, mem = a["groups"][0]
        gr = groups[code]
        gr["iri"] = giri
        gr["memberships"].append(mem)
        if a["status"] == "voldoende":
            gr["comparable"].append(a)
            if a.get("dev") is True:
                gr["deviating"].append(a)
        else:
            gr["excluded"].append(a)
    result = {"analysis_date": d.isoformat(), "reference_time": ref.isoformat(), "groups": {}, "no_group": len(no_group)}
    for code, gr in groups.items():
        out_dev = sum(len(o["deviating"]) for c, o in groups.items() if c != code)
        out_cmp = sum(len(o["comparable"]) for c, o in groups.items() if c != code)
        n_dev, n_cmp = len(gr["deviating"]), len(gr["comparable"])
        rate = n_dev / n_cmp if n_cmp else 0.0
        out_rate = out_dev / out_cmp if out_cmp else 0.0
        meets = (n_dev >= GROUP_RULE["min_deviating"] and rate >= GROUP_RULE["min_rate"]
                 and (out_rate == 0 or rate >= GROUP_RULE["min_rate_ratio"] * out_rate))
        result["groups"][code] = {
            "group_iri": gr["iri"], "deviating": n_dev, "comparable": n_cmp, "excluded": len(gr["excluded"]),
            "outside_deviating": out_dev, "outside_comparable": out_cmp, "meets_rule": meets,
            "deviating_animals": sorted(_rec_id(a["animalRec"]) for a in gr["deviating"]),
            "deviating_windows": sorted(_rec_id(a["winRec"]) for a in gr["deviating"]),
            "memberships": sorted(_rec_id(m) for m in gr["memberships"]),
            "excluded_animals": sorted(({"animal_id": _rec_id(a["animalRec"]), "reason": a.get("reason"), "status": a["status"]}
                                        for a in gr["excluded"]), key=lambda x: x["animal_id"]),
        }
    result["excluded_total"] = sum(v["excluded"] for v in result["groups"].values()) + len(no_group)
    result["comparable_total"] = sum(v["comparable"] for v in result["groups"].values())
    return result


def _context_for_group(g, gr: dict, d: date) -> dict:
    ref = timeutil.reference_time(d)
    start = ref - timedelta(days=GROUP_RULE["change_lookback_days"])
    giri = URIRef(gr["group_iri"])
    offers = queries.run(g, "rantsoenwijzigingen", group=giri, start=start, ref=ref)
    changes = []
    for o in offers:
        if o["from"] >= start:
            changes.append({"ration_offer_id": _rec_id(o["offerRec"]), "ration": f"{o['code']} versie {o['version']}",
                            "description": o.get("desc"), "valid_from": o["from"].isoformat(),
                            "recorded_at": o["recorded"].isoformat(), "known_before_signal": o["recorded"] <= ref})
    current = [o for o in offers if o["from"] <= ref and (o.get("to") is None or o["to"] > ref)]
    moves = queries.run(g, "groepswisselingen", group=giri, start=start, ref=ref)
    prov = queries.run(g, "gedeelde_herkomst", d=d, metric=GROUP_RULE["metric"])
    win_ids = set(gr["deviating_windows"])
    dev_devices, dev_deliveries, other_devices = Counter(), Counter(), Counter()
    seen_dev, seen_del, seen_other = set(), set(), set()
    for p in prov:
        wid = _rec_id(str(p["win"]))
        if wid not in win_ids:
            if p.get("dev") is False and p.get("deviceCode") and (wid, p["deviceCode"]) not in seen_other:
                other_devices[p["deviceCode"]] += 1
                seen_other.add((wid, p["deviceCode"]))
            continue
        if p.get("deviceCode") and (wid, p["deviceCode"]) not in seen_dev:
            dev_devices[p["deviceCode"]] += 1
            seen_dev.add((wid, p["deviceCode"]))
        if p.get("delivery") and (wid, str(p["delivery"])) not in seen_del:
            dev_deliveries[(_rec_id(str(p["delivery"])), p.get("deliveryLabel"))] += 1
            seen_del.add((wid, str(p["delivery"])))
    return {
        "current_rations": [{"ration_offer_id": _rec_id(o["offerRec"]), "ration": f"{o['code']} versie {o['version']}",
                             "description": o.get("desc")} for o in current],
        "preceding_changes": changes,
        "moves_into_group": [{"membership_id": _rec_id(m["memRec"]), "animal_id": _rec_id(str(m["animal"])),
                              "valid_from": m["from"].isoformat()} for m in moves],
        "shared_devices": [{"device": k, "deviating_windows": v, "non_deviating_windows": other_devices.get(k, 0)}
                           for k, v in dev_devices.most_common()],
        "shared_deliveries": [{"delivery_id": k[0], "filename": k[1], "deviating_windows": v} for k, v in dev_deliveries.most_common()],
    }


def group_text(code: str, gr: dict, ctx: dict, d: date) -> dict:
    """Deterministische Nederlandse uitleg. Bevat aantallen én noemers."""
    lines = [f"Op {_fmt(d)} hebben {gr['deviating']} van de {gr['comparable']} vergelijkbare dieren in voergroep "
             f"{code.title()} een afwijkend melkpatroon ({_pct(gr['deviating'], gr['comparable'])}), tegenover "
             f"{gr['outside_deviating']} van de {gr['outside_comparable']} vergelijkbare dieren buiten die groep "
             f"({_pct(gr['outside_deviating'], gr['outside_comparable'])})."]
    if ctx["preceding_changes"]:
        for c in ctx["preceding_changes"]:
            known = "toen al geregistreerd" if c["known_before_signal"] else "pas later geregistreerd"
            lines.append(f"Een geregistreerde rantsoenwijziging ging eraan vooraf: {c['ration']} vanaf "
                         f"{_fmt(date.fromisoformat(c['valid_from'][:10]))} ({known}).")
        lines.append("Dit is een mogelijke samenhang, geen bewezen oorzaak.")
    else:
        lines.append("Er is in de aanloopperiode geen rantsoenwijziging geregistreerd voor deze groep.")
    checks = ["Controleer de registratie van het aangeboden rantsoen en de voerbeschikbaarheid (aanbod is geen gemeten opname)."]
    if len(ctx["shared_devices"]) == 1:
        dv = ctx["shared_devices"][0]
        if dv["non_deviating_windows"] == 0:
            checks.append(f"Alle afwijkende vensters komen van melkplaats {dv['device']}, die door geen enkel niet-afwijkend "
                          "vergelijkbaar dier wordt gebruikt: controleer eerst of meetbron en export volledig zijn.")
        else:
            checks.append(f"Alle afwijkende vensters komen van melkplaats {dv['device']}; die wordt ook gebruikt door "
                          f"{dv['non_deviating_windows']} niet-afwijkende dieren. Controleer toch of de export volledig is.")
    else:
        checks.append("Controleer of een gedeelde meetbron of export de afwijking kan verklaren.")
    if ctx["moves_into_group"]:
        checks.append(f"{len(ctx['moves_into_group'])} dier(en) kwamen in de aanloop in deze groep: groepswisseling als alternatieve verklaring meenemen.")
    missing = ((f"Voor {gr['excluded']} dieren in deze groep" if gr['excluded'] else "Alle dieren in deze groep zijn vergelijkbaar. Voor")
               + f" in totaal {gr['excluded_total']} dieren op het bedrijf "
               "is de informatie onvoldoende of niet vergelijkbaar; zij tellen niet mee.")
    return {"text": " ".join(lines), "checks": checks, "missing": missing}


# ------------------------------------------------------------------ individuele regel

def individual_candidates(conn, farm_id: int, dates: list[date]) -> dict[int, dict]:
    """Dieren met afwijking in melk én herkauwen op dezelfde analysedatum (laatste datum telt)."""
    found: dict[int, dict] = {}
    for d in sorted(dates):
        rows = conn.execute(
            """SELECT m.animal_id, m.id AS milk_win, m.ratio AS milk_ratio, r.id AS rum_win, r.ratio AS rum_ratio,
                      m.delivery_ids AS milk_del, r.delivery_ids AS rum_del
               FROM observation_window m JOIN observation_window r
                 ON r.animal_id=m.animal_id AND r.analysis_date=m.analysis_date AND r.metric='herkauwen_min_dag'
               WHERE m.farm_id=%s AND m.metric='melk_massa_kg' AND m.analysis_date=%s
                 AND m.deviating IS TRUE AND r.deviating IS TRUE""", (farm_id, d)).fetchall()
        for r in rows:
            found[r["animal_id"]] = {**r, "date": d}
    return found


# ------------------------------------------------------------------ opslaan

def _evidence(conn, farm_id, signal_id, revision, items):
    for kind, table, ref_id, desc, payload in items:
        conn.execute("""INSERT INTO evidence (farm_id, signal_id, revision, kind, ref_table, ref_id, description, payload)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                     (farm_id, signal_id, revision, kind, table, ref_id, desc, json.dumps(payload, default=str)))


def upsert_signal(conn, farm_id, *, kind, rule, subject_key, title, urgency, ref_date, analysis, evidence, snapshot_version):
    now = timeutil.now()
    cur = conn.execute("SELECT * FROM signal WHERE farm_id=%s AND rule_id=%s AND subject_key=%s AND status='actief'",
                       (farm_id, rule["rule_id"], subject_key)).fetchone()
    if cur and cur["analysis"] == json.loads(json.dumps(analysis, default=str)):
        return cur["id"], "ongewijzigd"
    if cur:
        sid = cur["id"]
        rev = conn.execute("SELECT max(revision)+1 AS r FROM signal_revision WHERE signal_id=%s", (sid,)).fetchone()["r"]
        conn.execute("""UPDATE signal SET title=%s, urgency=%s, reference_date=%s, analysis=%s, graph_snapshot_version=%s, updated_at=%s
                        WHERE id=%s""", (title, urgency, ref_date, json.dumps(analysis, default=str), snapshot_version, now, sid))
        action = "bijgewerkt"
    else:
        sid = conn.execute("""INSERT INTO signal (farm_id, kind, rule_id, rule_version, subject_key, status, urgency, title,
                              reference_date, analysis, graph_snapshot_version, created_at, updated_at)
                              VALUES (%s,%s,%s,%s,%s,'actief',%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
                           (farm_id, kind, rule["rule_id"], rule["version"], subject_key, urgency, title, ref_date,
                            json.dumps(analysis, default=str), snapshot_version, now, now)).fetchone()["id"]
        rev = 1
        action = "nieuw"
    conn.execute("INSERT INTO signal_revision (signal_id, revision, created_at, status, analysis, note) VALUES (%s,%s,%s,'actief',%s,%s)",
                 (sid, rev, now, json.dumps(analysis, default=str), f"graaf-snapshot v{snapshot_version}"))
    _evidence(conn, farm_id, sid, rev, evidence)
    return sid, action


def retract_signal(conn, farm_id: int, signal_id: int, reason: str, data_issue: dict | None = None) -> None:
    now = timeutil.now()
    s = conn.execute("SELECT * FROM signal WHERE id=%s AND farm_id=%s", (signal_id, farm_id)).fetchone()
    if s is None or s["status"] != "actief":
        return
    rev = conn.execute("SELECT max(revision) AS r FROM signal_revision WHERE signal_id=%s", (signal_id,)).fetchone()["r"]
    conn.execute("UPDATE signal SET status='ingetrokken', retracted_at=%s, retract_reason=%s, updated_at=%s WHERE id=%s",
                 (now, reason, now, signal_id))
    conn.execute("INSERT INTO signal_revision (signal_id, revision, created_at, status, analysis, note) VALUES (%s,%s,%s,'ingetrokken',%s,%s)",
                 (signal_id, rev + 1, now, json.dumps(s["analysis"]), reason))
    # Bewijs van de laatste inhoudelijke revisie blijft verbonden (historie)
    conn.execute("""INSERT INTO evidence (farm_id, signal_id, revision, kind, ref_table, ref_id, description, payload)
                    SELECT farm_id, signal_id, %s, kind, ref_table, ref_id, description, payload FROM evidence
                    WHERE signal_id=%s AND revision=%s""", (rev + 1, signal_id, rev))
    if data_issue:
        conn.execute("""INSERT INTO data_issue (farm_id, source_id, kind, issue_key, title, details, created_at)
                        VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (farm_id, issue_key) DO NOTHING""",
                     (farm_id, data_issue.get("source_id"), data_issue["kind"], data_issue["key"], data_issue["title"],
                      json.dumps(data_issue.get("details", {}), default=str), now))


# ------------------------------------------------------------------ hoofdroutine

def run_analysis(conn, farm_id: int, snapshot_version: int | None = None) -> dict:
    meta, g = load_snapshot(conn, farm_id, snapshot_version)
    if meta is None:
        raise GraphBehind("nog geen graaf-snapshot")
    newest_calc = conn.execute("SELECT max(computed_job_id) AS j FROM observation_window WHERE farm_id=%s", (farm_id,)).fetchone()["j"]
    if newest_calc is not None and meta["checkpoint_job_id"] < newest_calc:
        raise GraphBehind(f"graaf-snapshot v{meta['version']} (checkpoint {meta['checkpoint_job_id']}) is ouder dan "
                          f"berekening {newest_calc}; conclusie uitgesteld")
    dates = [r["analysis_date"] for r in conn.execute(
        "SELECT DISTINCT analysis_date FROM observation_window WHERE farm_id=%s AND metric=%s ORDER BY 1",
        (farm_id, GROUP_RULE["metric"]))]
    summary = {"snapshot": meta["version"], "dates": [x.isoformat() for x in dates], "signals": []}
    # --- groepsregel: per groep de laatste analysedatum waarop de regel geldt
    latest: dict[str, tuple[date, dict, dict]] = {}
    for d in dates:
        res = analyze_group_date(g, farm_id, d)
        for code, gr in res["groups"].items():
            if gr["meets_rule"]:
                latest[code] = (d, {**gr, "excluded_total": res["excluded_total"]}, res)
    active = {r["subject_key"]: r for r in conn.execute(
        "SELECT * FROM signal WHERE farm_id=%s AND rule_id=%s AND status='actief'", (farm_id, GROUP_RULE["rule_id"]))}
    for code, (d, gr, res) in sorted(latest.items()):
        ctx = _context_for_group(g, gr, d)
        txt = group_text(code, gr, ctx, d)
        group_id = _rec_id(gr["group_iri"])
        analysis = {
            "rule": GROUP_RULE, "calc": WINDOW_CALC, "metric": GROUP_RULE["metric"], "threshold": METRICS[GROUP_RULE["metric"]]["threshold"],
            "analysis_date": d.isoformat(), "group": code, "group_id": group_id,
            "counts": {k: gr[k] for k in ("deviating", "comparable", "excluded", "outside_deviating", "outside_comparable")},
            "excluded_total": gr["excluded_total"], "comparable_total": res["comparable_total"],
            "percentages": {"in_group": _pct(gr["deviating"], gr["comparable"]), "outside": _pct(gr["outside_deviating"], gr["outside_comparable"])},
            "deviating_animals": gr["deviating_animals"], "excluded_animals": gr["excluded_animals"],
            "context": ctx, "explanation": txt, "graph_query": "vensters_met_groep + rantsoenwijzigingen + groepswisselingen + gedeelde_herkomst",
            "caveats": ["Een verband bewijst geen oorzaak.", "Groepsvoer is geen gemeten individuele voeropname.",
                        "Drempels zijn demonstratie-instellingen."],
        }
        ev = [("berekening", None, None, f"Regel {GROUP_RULE['rule_id']} v{GROUP_RULE['version']}, berekening {WINDOW_CALC['calc_id']}; "
               f"drempel melk venster/basis ≤ {METRICS['melk_massa_kg']['threshold']}", {"rule": GROUP_RULE, "calc": WINDOW_CALC}),
              ("graafvraag", "graph_snapshot", meta["version"], f"Kennisgraaf snapshot v{meta['version']}, sjabloon vensters_met_groep",
               {"analysis_date": d.isoformat(), "reference_time": res["reference_time"]})]
        ev += [("venster", "observation_window", w, "Afwijkend waarnemingsvenster", {}) for w in gr["deviating_windows"]]
        ev += [("lidmaatschap", "membership", m, f"Lidmaatschap voergroep {code.title()} geldig op peilmoment", {}) for m in gr["memberships"]]
        ev += [("rantsoen", "ration_offer", c["ration_offer_id"], f"Rantsoenaanbod {c['ration']}", c)
               for c in ctx["preceding_changes"] + ctx["current_rations"]]
        ev += [("levering", "raw_delivery", x["delivery_id"], f"Bronlevering {x['filename']}", x) for x in ctx["shared_deliveries"]]
        title = f"Groepssignaal voergroep {code.title()}: {gr['deviating']} van {gr['comparable']} dieren minder melk"
        sid, action = upsert_signal(conn, farm_id, kind="groep", rule=GROUP_RULE, subject_key=f"groep:{group_id}", title=title,
                                    urgency="normaal", ref_date=d, analysis=analysis, evidence=ev, snapshot_version=meta["version"])
        summary["signals"].append({"id": sid, "group": code, "action": action, "date": d.isoformat()})
        active.pop(f"groep:{group_id}", None)
    for key, s in active.items():
        reason = _retract_reason(conn, farm_id, s)
        retract_signal(conn, farm_id, s["id"], reason["text"], reason.get("issue"))
        summary["signals"].append({"id": s["id"], "action": "ingetrokken"})

    # --- individuele regel (twee bronnen)
    cands = individual_candidates(conn, farm_id, dates)
    active = {r["subject_key"]: r for r in conn.execute(
        "SELECT * FROM signal WHERE farm_id=%s AND rule_id=%s AND status='actief'", (farm_id, INDIVIDUAL_RULE["rule_id"]))}
    for aid, c in sorted(cands.items()):
        name = conn.execute("SELECT display_name FROM animal WHERE id=%s", (aid,)).fetchone()["display_name"]
        stall = _stall_at(conn, aid, timeutil.reference_time(c["date"]))
        analysis = {"rule": INDIVIDUAL_RULE, "calc": WINDOW_CALC, "analysis_date": c["date"].isoformat(), "animal_id": aid,
                    "milk_ratio": float(c["milk_ratio"]), "rumination_ratio": float(c["rum_ratio"]),
                    "explanation": {"text": f"Koe {stall or '?'} ({name}) geeft op {_fmt(c['date'])} {round(100 * (1 - float(c['milk_ratio'])))}% "
                                            f"minder melk dan in haar eigen basisperiode en herkauwt {round(100 * (1 - float(c['rum_ratio'])))}% minder. "
                                            "Twee onafhankelijke bronnen (melksysteem en herkauwsensoren) wijzen dezelfde kant op.",
                                    "checks": ["Bekijk het dier vandaag en leg de waarneming vast.",
                                               "Volg het geldige bedrijfsprotocol; diagnose en behandeling zijn aan de dierenarts."],
                                    "missing": "Geen behandel- of gezondheidsregistratie gekoppeld: daarover is niets bekend."},
                    "caveats": ["Drempels zijn demonstratie-instellingen, af te stemmen met de dierenarts.", "Geen diagnose."]}
        ev = [("berekening", None, None, f"Regel {INDIVIDUAL_RULE['rule_id']} v{INDIVIDUAL_RULE['version']}", {"rule": INDIVIDUAL_RULE}),
              ("venster", "observation_window", c["milk_win"], f"Melkvenster (venster/basis {float(c['milk_ratio']):.2f})", {}),
              ("venster", "observation_window", c["rum_win"], f"Herkauwvenster (venster/basis {float(c['rum_ratio']):.2f})", {})]
        ev += [("levering", "raw_delivery", x, "Bronlevering", {}) for x in sorted(set(c["milk_del"]) | set(c["rum_del"]))]
        sid, action = upsert_signal(conn, farm_id, kind="individueel", rule=INDIVIDUAL_RULE, subject_key=f"dier:{aid}",
                                    title=f"Koe {stall or '?'}: minder melk én minder herkauwen", urgency=INDIVIDUAL_RULE["urgency"],
                                    ref_date=c["date"], analysis=analysis, evidence=ev, snapshot_version=meta["version"])
        summary["signals"].append({"id": sid, "animal": aid, "action": action})
        active.pop(f"dier:{aid}", None)
    for key, s in active.items():
        retract_signal(conn, farm_id, s["id"], "Niet meer onderbouwd na herberekening met nieuwe gegevens.")
        summary["signals"].append({"id": s["id"], "action": "ingetrokken"})
    return summary


def _stall_at(conn, animal_id: int, at) -> str | None:
    r = conn.execute("""SELECT value FROM animal_identifier WHERE animal_id=%s AND scheme='stalnummer'
                        AND (valid_from IS NULL OR valid_from <= %s) AND (valid_to IS NULL OR valid_to > %s)""",
                     (animal_id, at, at)).fetchone()
    return r["value"] if r else None


def _retract_reason(conn, farm_id: int, s: dict) -> dict:
    late = conn.execute("""SELECT * FROM data_issue WHERE farm_id=%s AND kind='nagekomen_gegevens' AND status='open'
                           ORDER BY id DESC LIMIT 1""", (farm_id,)).fetchone()
    days = set(late["details"].get("dagen", {}).keys()) if late else set()
    a = s["analysis"]
    ref = date.fromisoformat(a["analysis_date"])
    affected = sorted(x for x in days if ref - timedelta(days=WINDOW_CALC["baseline_days"][0]) <= date.fromisoformat(x) <= ref)
    if affected:
        text = (f"Ingetrokken: na nagekomen gegevens voor {', '.join(date.fromisoformat(x).strftime('%d-%m-%Y') for x in affected)} geldt de regel niet meer. "
                "De afwijking kwam door een onvolledige levering, niet door de dieren. Historie blijft bewaard.")
        return {"text": text, "issue": {"kind": "signaal_door_gegevensprobleem", "key": f"signaal-ingetrokken:{s['id']}",
                                        "title": f"{s['title']} — bleek een gegevensprobleem (onvolledige levering)",
                                        "details": {"signal_id": s["id"], "dagen": affected, "data_issue": late["id"]}}}
    return {"text": "Niet meer onderbouwd na herberekening met nieuwe gegevens. Historie blijft bewaard."}


# ------------------------------------------------------------------ inspectie (tegenvoorbeeld)

def inspect_signal(conn, farm_id: int, signal_id: int) -> dict:
    """Controleer of afwijkende vensters door ontbrekende melkingen verklaard kunnen worden."""
    s = conn.execute("SELECT * FROM signal WHERE id=%s AND farm_id=%s", (signal_id, farm_id)).fetchone()
    if s is None:
        return {"error": "onbekend signaal"}
    a = s["analysis"]
    animals = a.get("deviating_animals") or ([a["animal_id"]] if a.get("animal_id") else [])
    ref = date.fromisoformat(a["analysis_date"])
    start = ref - timedelta(days=WINDOW_CALC["baseline_days"][0])
    rows = conn.execute("""SELECT o.animal_id, o.business_date, count(*) AS n, array_agg(DISTINCT d.code) AS devices,
                                  array_agg(DISTINCT o.delivery_id) AS deliveries
                           FROM observation o LEFT JOIN device d ON d.id=o.device_id
                           WHERE o.farm_id=%s AND o.metric='melk_massa_kg' AND o.superseded_at IS NULL
                             AND o.animal_id = ANY(%s) AND o.business_date BETWEEN %s AND %s
                           GROUP BY o.animal_id, o.business_date""", (farm_id, animals, start, ref)).fetchall()
    per_animal = defaultdict(dict)
    for r in rows:
        per_animal[r["animal_id"]][r["business_date"]] = r
    short = defaultdict(list)
    for aid, days in per_animal.items():
        typical = sorted(x["n"] for x in days.values())[len(days) // 2] if days else 0
        for dd, r in days.items():
            if r["n"] < typical:
                short[dd.isoformat()].append({"animal_id": aid, "melkingen": r["n"], "gebruikelijk": typical,
                                              "melkplaats": r["devices"], "leveringen": r["deliveries"]})
    findings = []
    for dd, items in sorted(short.items()):
        devices = Counter(x for i in items for x in i["melkplaats"] if x)
        deliveries = Counter(x for i in items for x in i["leveringen"])
        findings.append({"datum": dd, "dieren_met_minder_melkingen": len(items), "van_afwijkende_dieren": len(animals),
                         "melkplaatsen": dict(devices), "leveringen": dict(deliveries)})
    suspicious = [f for f in findings if f["dieren_met_minder_melkingen"] >= max(3, len(animals) // 2)]
    if suspicious:
        f = suspicious[0]
        verdict = (f"Mogelijk gegevensprobleem: op {date.fromisoformat(str(f['datum'])).strftime('%d-%m-%Y')} hebben {f['dieren_met_minder_melkingen']} van de "
                   f"{f['van_afwijkende_dieren']} afwijkende dieren minder melkingen dan gebruikelijk, via "
                   f"{', '.join(f['melkplaatsen'])}. Controleer of de export volledig was voordat u conclusies trekt.")
    else:
        verdict = "Geen aanwijzing gevonden dat ontbrekende melkingen de afwijking verklaren (alleen melkfrequentie gecontroleerd)."
    return {"signal_id": signal_id, "verdict": verdict, "data_problem_suspected": bool(suspicious), "findings": findings,
            "method": "Aantal melkingen per dier per dag vergeleken met het gebruikelijke aantal (mediaan) in de periode."}
