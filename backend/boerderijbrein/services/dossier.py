"""Koedossier: één tijdlijn met identiteit, groepen, gebeurtenissen, metingen, signalen, taken en notities.

known_at maakt een historische weergave mogelijk: alleen wat toen bekend was.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from .. import timeutil
from ..analysis.coverage import last_complete_day
from ..analysis.windows import daily_series


def _stall_now(conn, animal_id, at):
    r = conn.execute("""SELECT value FROM animal_identifier WHERE animal_id=%s AND scheme='stalnummer'
                        AND (valid_from IS NULL OR valid_from <= %s) AND (valid_to IS NULL OR valid_to > %s)""",
                     (animal_id, at, at)).fetchone()
    return r["value"] if r else None


def search(conn, farm_id: int, q: str = "", limit: int = 200) -> list[dict]:
    now = timeutil.now()
    q = (q or "").strip()
    rows = conn.execute(
        """SELECT a.id, a.display_name, lev.value AS levensnummer,
                  (SELECT value FROM animal_identifier i WHERE i.animal_id=a.id AND i.scheme='stalnummer'
                     AND (i.valid_from IS NULL OR i.valid_from <= %(now)s) AND (i.valid_to IS NULL OR i.valid_to > %(now)s) LIMIT 1) AS stall,
                  (SELECT g.code FROM membership m JOIN animal_group g ON g.id=m.group_id WHERE m.animal_id=a.id
                     AND g.purpose='voergroep' AND m.valid_from <= %(now)s AND (m.valid_to IS NULL OR m.valid_to > %(now)s) LIMIT 1) AS groep,
                  (SELECT count(*) FROM signal s WHERE s.farm_id=a.farm_id AND s.status='actief' AND
                     (s.subject_key='dier:' || a.id OR (s.analysis->'deviating_animals') @> to_jsonb(a.id))) AS open_signals
           FROM animal a LEFT JOIN animal_identifier lev ON lev.animal_id=a.id AND lev.scheme='levensnummer'
           WHERE a.farm_id=%(farm)s
             AND (%(q)s = '' OR lev.value ILIKE %(like)s OR a.display_name ILIKE %(like)s OR EXISTS (
                  SELECT 1 FROM animal_identifier i WHERE i.animal_id=a.id AND i.scheme='stalnummer' AND i.value=%(q)s))
           ORDER BY open_signals DESC, a.id LIMIT %(limit)s""",
        {"now": now, "farm": farm_id, "q": q, "like": f"%{q}%", "limit": limit}).fetchall()
    return rows


def resolve_mention(conn, farm_id: int, text: str) -> dict:
    """Herken 'koe 381' in een notitie. Stelt alleen kandidaten voor; de gebruiker bevestigt."""
    m = re.search(r"\b(?:koe|dier|nr\.?|nummer)\s*(\d{1,5})\b", text, re.IGNORECASE)
    if not m:
        return {"number": None, "candidates": [], "message": "Geen diernummer herkend; kies het dier zelf."}
    nr = m.group(1)
    now = timeutil.now()
    rows = conn.execute("""SELECT a.id, a.display_name, i.valid_from, i.valid_to,
                                  (i.valid_from IS NULL OR i.valid_from <= %s) AND (i.valid_to IS NULL OR i.valid_to > %s) AS current
                           FROM animal_identifier i JOIN animal a ON a.id=i.animal_id
                           WHERE i.farm_id=%s AND i.scheme='stalnummer' AND i.value=%s ORDER BY current DESC, a.id""",
                        (now, now, farm_id, nr)).fetchall()
    msg = ("Stalnummer is in het verleden aan meerdere dieren gekoppeld geweest; controleer het dier." if len(rows) > 1
           else "Controleer of dit het bedoelde dier is." if rows else f"Stalnummer {nr} is niet bekend.")
    return {"number": nr, "candidates": rows, "message": msg}


def _event_view(conn, animal_id: int, known_at: datetime | None) -> list[dict]:
    rows = conn.execute("""SELECT e.*, s.name AS source_name, s.code AS source_code FROM farm_event e JOIN source s ON s.id=e.source_id
                           WHERE e.animal_id=%s ORDER BY e.event_time, e.id""", (animal_id,)).fetchall()
    out = []
    for r in rows:
        known = known_at is None or r["recorded_at"] <= known_at
        current_then = r["superseded_at"] is None or (known_at is not None and r["superseded_at"] > known_at)
        if not known:
            continue
        r["current"] = current_then
        r["date"] = r["event_time"].astimezone(timeutil.FARM_TZ).date().isoformat()
        out.append(r)
    return out


def lactation(events: list[dict], at: datetime) -> dict:
    calvings = [e for e in events if e["kind"] == "afkalven" and e["current"] and e["event_time"] <= at]
    if not calvings:
        return {"status": "onbekend", "text": "Geen afkalfdatum bekend; lactatiestadium onbekend."}
    latest = max(calvings, key=lambda e: e["event_time"])
    near = [e for e in calvings if abs((e["event_time"] - latest["event_time"]).days) <= 30]
    dates = sorted({e["date"] for e in near})
    def nl(d) -> str:
        try:
            return date.fromisoformat(str(d)[:10]).strftime("%d-%m-%Y")
        except ValueError:
            return str(d)
    if len(dates) > 1:
        return {"status": "conflict", "text": "Bronnen geven verschillende afkalfdata: " +
                "; ".join(f"{nl(e['date'])} ({e['source_name']})" for e in near) +
                ". Geen bronvoorkeur vastgelegd: lactatiedagen niet berekend.", "sources": [e["source_code"] for e in near]}
    dim = (at.astimezone(timeutil.FARM_TZ).date() - latest["event_time"].astimezone(timeutil.FARM_TZ).date()).days
    srcs = sorted({e["source_name"] for e in near})
    return {"status": "bekend", "days_in_milk": dim, "calving_date": latest["date"], "sources": srcs,
            "text": f"{dim} dagen in lactatie (afgekalfd {nl(latest['date'])}; bron: {', '.join(srcs)})."}


def detail(conn, farm_id: int, animal_id: int, known_at: datetime | None = None) -> dict | None:
    a = conn.execute("SELECT * FROM animal WHERE id=%s AND farm_id=%s", (animal_id, farm_id)).fetchone()
    if a is None:
        return None
    at = known_at or timeutil.now()
    ids = conn.execute("""SELECT i.scheme, i.value, i.valid_from, i.valid_to, s.name AS source_name, i.delivery_id
                          FROM animal_identifier i LEFT JOIN source s ON s.id=i.source_id WHERE i.animal_id=%s
                          ORDER BY i.scheme, i.valid_from NULLS FIRST""", (animal_id,)).fetchall()
    groups = conn.execute("""SELECT m.id, g.code, g.name, g.purpose, m.valid_from, m.valid_to, m.recorded_at, s.name AS source_name,
                                    m.source_record_id, m.delivery_id
                             FROM membership m JOIN animal_group g ON g.id=m.group_id JOIN source s ON s.id=m.source_id
                             WHERE m.animal_id=%s AND m.recorded_at <= %s ORDER BY m.valid_from""", (animal_id, at)).fetchall()
    events = _event_view(conn, animal_id, known_at)
    end = timeutil.business_date(at)
    start = end - timedelta(days=20)
    completeness = {}
    for metric, code in (("melk_massa_kg", "MELK"), ("herkauwen_min_dag", "SENS")):
        sid = conn.execute("SELECT id FROM source WHERE farm_id=%s AND code=%s", (farm_id, code)).fetchone()
        completeness[metric] = last_complete_day(conn, farm_id, sid["id"], metric) if sid else None
    series = {}
    for metric in ("melk_massa_kg", "melk_volume_l", "herkauwen_min_dag"):
        pts = daily_series(conn, animal_id, metric, start, end)
        lcd = completeness.get(metric if metric != "melk_volume_l" else "melk_massa_kg")
        for p in pts:
            p["complete"] = lcd is not None and p["date"] <= lcd.isoformat()
        series[metric] = pts
    # Nieuwste venster per meetgrootheid: bronnen lopen niet gelijk (herkauwen kan een dag achter liggen).
    windows = conn.execute("""SELECT DISTINCT ON (metric) * FROM observation_window WHERE animal_id=%s
                              ORDER BY metric, analysis_date DESC, id DESC""", (animal_id,)).fetchall()
    sigs = conn.execute("""SELECT id, title, status, urgency, reference_date, retract_reason, kind FROM signal
                           WHERE farm_id=%s AND (subject_key=%s OR (analysis->'deviating_animals') @> to_jsonb(%s::int))
                           ORDER BY status, reference_date DESC""", (farm_id, f"dier:{animal_id}", animal_id)).fetchall()
    tasks = conn.execute("""SELECT t.id, t.title, t.status, t.due_date, u.name AS owner_name FROM task t
                            JOIN task_animal ta ON ta.task_id=t.id LEFT JOIN app_user u ON u.id=t.owner_user_id
                            WHERE ta.animal_id=%s ORDER BY t.id DESC""", (animal_id,)).fetchall()
    outcomes = conn.execute("""SELECT o.text, o.observed_at, u.name AS by_name, t.title AS task_title FROM outcome o
                               JOIN task t ON t.id=o.task_id JOIN task_animal ta ON ta.task_id=t.id JOIN app_user u ON u.id=o.recorded_by
                               WHERE ta.animal_id=%s ORDER BY o.observed_at DESC""", (animal_id,)).fetchall()
    notes = conn.execute("""SELECT n.id, n.text, n.status, n.created_at, u.name AS author FROM note n JOIN app_user u ON u.id=n.author_id
                            WHERE n.animal_id=%s ORDER BY n.created_at DESC""", (animal_id,)).fetchall()
    lev = next((i["value"] for i in ids if i["scheme"] == "levensnummer"), None)
    return {
        "animal": {**a, "levensnummer": lev, "stall": _stall_now(conn, animal_id, at)},
        "known_at": known_at.isoformat() if known_at else None,
        "identifiers": ids, "groups": groups, "events": events, "lactation": lactation(events, at),
        "series": series, "last_complete_day": {k: v.isoformat() if v else None for k, v in completeness.items()},
        "windows": windows, "signals": sigs, "tasks": tasks, "outcomes": outcomes, "notes": notes,
        "missing": [m for m in [
            "Geen behandel- of medicatieregistratie gekoppeld (onbekend, niet 'geen behandeling').",
            "Geen drachtigheidsregistratie gekoppeld (onbekend).",
            None if series["melk_massa_kg"] else "Geen melkgegevens in kg in de laatste 21 dagen.",
        ] if m],
    }


def add_note(conn, farm_id: int, animal_id: int, user_id: int, text: str, confirmed: bool) -> dict:
    if not conn.execute("SELECT 1 FROM animal WHERE id=%s AND farm_id=%s", (animal_id, farm_id)).fetchone():
        raise ValueError("onbekend dier")
    if not text.strip():
        raise ValueError("lege notitie")
    now = timeutil.now()
    return conn.execute("""INSERT INTO note (farm_id, animal_id, text, status, author_id, created_at, confirmed_at)
                           VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
                        (farm_id, animal_id, text.strip()[:2000], "bevestigd" if confirmed else "concept", user_id, now,
                         now if confirmed else None)).fetchone()


def export_markdown(d: dict) -> str:
    """Overzicht voor bijvoorbeeld een dierenartsbezoek. Wordt alleen gedownload, nooit automatisch verstuurd."""
    a = d["animal"]
    lines = [f"# Dossier koe {a['stall'] or '?'} — {a['display_name'] or ''}", "",
             "_SYNTHETISCHE DEMONSTRATIEGEGEVENS_", "",
             f"- Levensnummer: {a['levensnummer']}", f"- Lactatie: {d['lactation']['text']}", "", "## Signalen"]
    lines += [f"- [{s['status']}] {s['title']} ({s['reference_date']})" for s in d["signals"]] or ["- geen"]
    lines += ["", "## Taken"] + ([f"- [{t['status']}] {t['title']}" for t in d["tasks"]] or ["- geen"])
    lines += ["", "## Uitkomsten"] + ([f"- {o['observed_at']:%d-%m-%Y}: {o['text']} ({o['by_name']})" for o in d["outcomes"]] or ["- geen"])
    lines += ["", "## Notities"] + ([f"- [{n['status']}] {n['text']} ({n['author']})" for n in d["notes"]] or ["- geen"])
    lines += ["", "## Wat ontbreekt"] + [f"- {m}" for m in d["missing"]]
    return "\n".join(lines) + "\n"
