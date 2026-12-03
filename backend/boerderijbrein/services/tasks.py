"""Taken en uitkomsten. Taken die het systeem voorstelt zijn concepten tot een mens ze bevestigt."""
from __future__ import annotations

from datetime import date, datetime, timedelta

from .. import jobs, timeutil


class TaskError(ValueError):
    pass


TRANSITIONS = {
    "concept": {"nieuw", "toegewezen", "afgewezen"},
    "nieuw": {"gezien", "toegewezen", "in_uitvoering", "afgewezen"},
    "gezien": {"toegewezen", "in_uitvoering", "afgewezen"},
    "toegewezen": {"toegewezen", "in_uitvoering", "afgerond", "afgewezen"},
    "in_uitvoering": {"toegewezen", "afgerond", "afgewezen"},
    "afgerond": set(),
    "afgewezen": set(),
}
OPEN = ("concept", "nieuw", "gezien", "toegewezen", "in_uitvoering")
PROTOCOL_FOR_RULE = {"groepsafwijking": "CTRL-RANTSOEN", "melk_en_herkauwen": "KOE-AFWIJKEND"}


def valid_protocol(conn, farm_id: int, code: str, at: date) -> dict | None:
    """Alleen een op dat moment geldige versie; een verlopen versie wordt nooit stilzwijgend gebruikt."""
    return conn.execute("""SELECT * FROM protocol WHERE farm_id=%s AND code=%s AND valid_from <= %s
                           AND (valid_to IS NULL OR valid_to >= %s) ORDER BY valid_from DESC LIMIT 1""",
                        (farm_id, code, at, at)).fetchone()


def _history(conn, task_id, user_id, frm, to, note=None):
    conn.execute("INSERT INTO task_history (task_id, at, by_user_id, from_status, to_status, note) VALUES (%s,%s,%s,%s,%s,%s)",
                 (task_id, timeutil.now(), user_id, frm, to, note))


def _get(conn, farm_id, task_id) -> dict:
    t = conn.execute("SELECT * FROM task WHERE id=%s AND farm_id=%s FOR UPDATE", (task_id, farm_id)).fetchone()
    if t is None:
        raise TaskError("taak niet gevonden")
    return t


def draft_from_signal(conn, farm_id: int, signal_id: int, user_id: int) -> dict:
    s = conn.execute("SELECT * FROM signal WHERE id=%s AND farm_id=%s", (signal_id, farm_id)).fetchone()
    if s is None:
        raise TaskError("signaal niet gevonden")
    if s["status"] != "actief":
        raise TaskError("signaal is ingetrokken; maak geen nieuwe taak op een ingetrokken conclusie")
    existing = conn.execute(f"SELECT * FROM task WHERE signal_id=%s AND status IN {OPEN} ORDER BY id LIMIT 1", (signal_id,)).fetchone()
    if existing:
        return existing
    a = s["analysis"]
    today = timeutil.business_date(timeutil.now())
    proto = valid_protocol(conn, farm_id, PROTOCOL_FOR_RULE.get(s["rule_id"], ""), today)
    checks = a.get("explanation", {}).get("checks", [])
    desc = "\n".join(f"- {c}" for c in checks)
    if proto:
        desc += f"\n\nWerkinstructie: {proto['title']} (versie {proto['version']}, goedgekeurd door {proto['approved_by'] or 'niemand'})."
    else:
        desc += "\n\nGeen geldige werkinstructie gevonden voor deze situatie."
    title = ("Controleer rantsoen en voerbeschikbaarheid — " if s["rule_id"] == "groepsafwijking" else "Bekijk dier — ") + s["title"]
    now = timeutil.now()
    t = conn.execute("""INSERT INTO task (farm_id, signal_id, title, description, status, protocol_id, created_by, created_at, due_date)
                        VALUES (%s,%s,%s,%s,'concept',%s,%s,%s,%s) RETURNING *""",
                     (farm_id, signal_id, title[:200], desc, proto["id"] if proto else None, user_id, now, today)).fetchone()
    animals = a.get("deviating_animals") or ([a["animal_id"]] if a.get("animal_id") else [])
    for aid in animals:
        conn.execute("INSERT INTO task_animal (task_id, animal_id) VALUES (%s,%s) ON CONFLICT DO NOTHING", (t["id"], aid))
    _history(conn, t["id"], user_id, None, "concept", "voorgesteld op basis van signaal")
    jobs.enqueue(conn, farm_id, "project_graph", {"analyze": False, "reason": "taak"})
    return t


def create_manual(conn, farm_id: int, user_id: int, title: str, animal_ids: list[int], due: date | None, owner_id: int | None) -> dict:
    if not title.strip():
        raise TaskError("titel ontbreekt")
    for aid in animal_ids:
        if not conn.execute("SELECT 1 FROM animal WHERE id=%s AND farm_id=%s", (aid, farm_id)).fetchone():
            raise TaskError("onbekend dier")
    now = timeutil.now()
    status = "toegewezen" if owner_id else "nieuw"
    t = conn.execute("""INSERT INTO task (farm_id, title, status, owner_user_id, due_date, created_by, created_at, confirmed_at, confirmed_by)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *""",
                     (farm_id, title.strip()[:200], status, owner_id, due, user_id, now, now, user_id)).fetchone()
    for aid in animal_ids:
        conn.execute("INSERT INTO task_animal VALUES (%s,%s) ON CONFLICT DO NOTHING", (t["id"], aid))
    _history(conn, t["id"], user_id, None, status, "handmatig aangemaakt")
    jobs.enqueue(conn, farm_id, "project_graph", {"analyze": False, "reason": "taak"})
    return t


def _check_owner(conn, farm_id, owner_id):
    if owner_id is not None and not conn.execute("SELECT 1 FROM app_user WHERE id=%s AND farm_id=%s", (owner_id, farm_id)).fetchone():
        raise TaskError("verantwoordelijke hoort niet bij dit bedrijf")


def confirm(conn, farm_id: int, task_id: int, user_id: int, owner_id: int | None, due: date | None) -> dict:
    t = _get(conn, farm_id, task_id)
    if t["status"] != "concept":
        raise TaskError("alleen een concepttaak kan worden bevestigd")
    _check_owner(conn, farm_id, owner_id)
    to = "toegewezen" if owner_id else "nieuw"
    conn.execute("""UPDATE task SET status=%s, owner_user_id=%s, due_date=%s, confirmed_at=%s, confirmed_by=%s WHERE id=%s""",
                 (to, owner_id, due or t["due_date"], timeutil.now(), user_id, task_id))
    _history(conn, task_id, user_id, "concept", to, "bevestigd door gebruiker")
    jobs.enqueue(conn, farm_id, "project_graph", {"analyze": False, "reason": "taak"})
    return _get(conn, farm_id, task_id)


def transition(conn, farm_id: int, task_id: int, user_id: int, to: str, note: str | None = None,
               owner_id: int | None = None, due: date | None = None) -> dict:
    t = _get(conn, farm_id, task_id)
    if to not in TRANSITIONS.get(t["status"], set()):
        raise TaskError(f"overgang {t['status']} → {to} is niet toegestaan")
    if t["status"] == "concept" and to != "afgewezen":
        raise TaskError("bevestig de concepttaak eerst")
    postpone = to == "toegewezen" and t["status"] in ("toegewezen", "in_uitvoering")
    if postpone:
        if not (note and note.strip()) or not (owner_id or t["owner_user_id"]) or not due:
            raise TaskError("uitstel vraagt een reden, een eigenaar en een terugkommoment")
    if to == "afgewezen" and not (note and note.strip()):
        raise TaskError("geef een reden bij afwijzen")
    if to == "afgerond" and not conn.execute("SELECT 1 FROM outcome WHERE task_id=%s", (task_id,)).fetchone():
        raise TaskError("leg eerst een uitkomst vast")
    _check_owner(conn, farm_id, owner_id)
    conn.execute("""UPDATE task SET status=%s, owner_user_id=coalesce(%s, owner_user_id), due_date=coalesce(%s, due_date),
                    postpone_reason=CASE WHEN %s THEN %s ELSE postpone_reason END WHERE id=%s""",
                 (to, owner_id, due, postpone, note, task_id))
    _history(conn, task_id, user_id, t["status"], to, note)
    jobs.enqueue(conn, farm_id, "project_graph", {"analyze": False, "reason": "taak"})
    return _get(conn, farm_id, task_id)


def record_outcome(conn, farm_id: int, task_id: int, user_id: int, text: str, observed_at: datetime | None = None,
                   close: bool = True) -> dict:
    t = _get(conn, farm_id, task_id)
    if t["status"] in ("concept", "afgerond", "afgewezen"):
        raise TaskError("uitkomst vastleggen kan alleen bij een bevestigde, open taak")
    if not text or not text.strip():
        raise TaskError("beschrijf wat is waargenomen")
    now = timeutil.now()
    conn.execute("INSERT INTO outcome (farm_id, task_id, text, observed_at, recorded_by, recorded_at) VALUES (%s,%s,%s,%s,%s,%s)",
                 (farm_id, task_id, text.strip()[:2000], observed_at or now, user_id, now))
    if close:
        conn.execute("UPDATE task SET status='afgerond' WHERE id=%s", (task_id,))
        _history(conn, task_id, user_id, t["status"], "afgerond", "uitkomst vastgelegd")
    jobs.enqueue(conn, farm_id, "project_graph", {"analyze": False, "reason": "uitkomst"})
    return _get(conn, farm_id, task_id)


def list_tasks(conn, farm_id: int, include_closed: bool = False) -> list[dict]:
    where = "" if include_closed else f"AND t.status IN {OPEN}"
    rows = conn.execute(f"""SELECT t.*, u.name AS owner_name, s.title AS signal_title, s.status AS signal_status,
                               (SELECT count(*) FROM task_animal ta WHERE ta.task_id=t.id) AS n_animals
                            FROM task t LEFT JOIN app_user u ON u.id=t.owner_user_id LEFT JOIN signal s ON s.id=t.signal_id
                            WHERE t.farm_id=%s {where} ORDER BY t.due_date NULLS LAST, t.id""", (farm_id,)).fetchall()
    return rows


def task_detail(conn, farm_id: int, task_id: int) -> dict:
    t = conn.execute("""SELECT t.*, u.name AS owner_name FROM task t LEFT JOIN app_user u ON u.id=t.owner_user_id
                        WHERE t.id=%s AND t.farm_id=%s""", (task_id, farm_id)).fetchone()
    if t is None:
        raise TaskError("taak niet gevonden")
    t["animals"] = conn.execute("""SELECT a.id, a.display_name,
                                      (SELECT value FROM animal_identifier i WHERE i.animal_id=a.id AND i.scheme='stalnummer'
                                       AND i.valid_to IS NULL LIMIT 1) AS stall
                                   FROM task_animal ta JOIN animal a ON a.id=ta.animal_id WHERE ta.task_id=%s ORDER BY a.id""",
                                (task_id,)).fetchall()
    t["history"] = conn.execute("""SELECT h.*, u.name AS by_name FROM task_history h JOIN app_user u ON u.id=h.by_user_id
                                   WHERE task_id=%s ORDER BY h.id""", (task_id,)).fetchall()
    t["outcomes"] = conn.execute("""SELECT o.*, u.name AS by_name FROM outcome o JOIN app_user u ON u.id=o.recorded_by
                                    WHERE task_id=%s ORDER BY o.id""", (task_id,)).fetchall()
    t["protocol"] = conn.execute("SELECT * FROM protocol WHERE id=%s", (t["protocol_id"],)).fetchone() if t["protocol_id"] else None
    t["allowed_transitions"] = sorted(TRANSITIONS[t["status"]])
    return t


__all__ = ["timedelta"]
