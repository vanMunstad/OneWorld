"""Dagstart: alle urgente punten, max. 5 overige, taken met terugkommoment, gegevensproblemen en bronactualiteit."""
from __future__ import annotations

from .. import jobs, timeutil
from ..analysis.coverage import source_health
from .tasks import OPEN

MAX_NON_URGENT = 5


def graph_status(conn, farm_id: int) -> dict:
    snap = conn.execute("""SELECT version, checkpoint_job_id, data_cutoff, created_at, triple_count, shacl_conforms, content_hash
                           FROM graph_snapshot WHERE farm_id=%s ORDER BY version DESC LIMIT 1""", (farm_id,)).fetchone()
    pending = jobs.pending(conn, farm_id)
    last_job = conn.execute("SELECT max(id) AS j FROM job WHERE farm_id=%s", (farm_id,)).fetchone()["j"]
    return {"snapshot": snap, "pending_jobs": pending, "latest_job": last_job,
            "behind": bool(pending) or (snap is not None and last_job is not None and snap["checkpoint_job_id"] < last_job and pending > 0),
            "text": ("Verwerking loopt: conclusies kunnen nog veranderen." if pending else "Alle opdrachten verwerkt.")}


def today(conn, farm_id: int) -> dict:
    now = timeutil.now()
    sigs = conn.execute("""SELECT s.id, s.kind, s.title, s.urgency, s.reference_date, s.workflow_status, s.rule_id,
                                  s.analysis->'explanation'->>'text' AS summary,
                                  (SELECT t.id FROM task t WHERE t.signal_id=s.id AND t.status IN %s ORDER BY t.id LIMIT 1) AS open_task_id,
                                  (SELECT max(o.recorded_at) FROM task t JOIN outcome o ON o.task_id=t.id
                                    WHERE t.signal_id=s.id AND t.status='afgerond') AS handled_at,
                                  (SELECT o.text FROM task t JOIN outcome o ON o.task_id=t.id WHERE t.signal_id=s.id
                                    AND t.status='afgerond' ORDER BY o.recorded_at DESC, o.id DESC LIMIT 1) AS handled_text
                           FROM signal s WHERE s.farm_id=%s AND s.status='actief'
                           ORDER BY (s.urgency='urgent') DESC, s.reference_date DESC, s.id""" % (str(OPEN), "%s"), (farm_id,)).fetchall()
    # Een signaal met een afgeronde taak (en geen open taak) is opgevolgd: niet opnieuw als aandachtspunt tonen.
    handled = [s for s in sigs if s["handled_at"] is not None and s["open_task_id"] is None]
    active = [s for s in sigs if s not in handled]
    urgent = [s for s in active if s["urgency"] == "urgent"]
    other = [s for s in active if s["urgency"] != "urgent"]
    retracted = conn.execute("""SELECT id, title, retract_reason, retracted_at FROM signal WHERE farm_id=%s AND status='ingetrokken'
                                AND retracted_at > %s - interval '7 days' ORDER BY retracted_at DESC""", (farm_id, now)).fetchall()
    tasks = conn.execute(f"""SELECT t.id, t.title, t.status, t.due_date, t.postpone_reason, u.name AS owner_name FROM task t
                             LEFT JOIN app_user u ON u.id=t.owner_user_id WHERE t.farm_id=%s AND t.status IN {OPEN}
                             AND t.status<>'concept' ORDER BY t.due_date NULLS LAST, t.id""", (farm_id,)).fetchall()
    today_d = timeutil.business_date(now)
    issues = conn.execute("SELECT * FROM data_issue WHERE farm_id=%s AND status='open' ORDER BY created_at DESC", (farm_id,)).fetchall()
    quarantine = conn.execute("SELECT count(*) AS n FROM quarantine_row WHERE farm_id=%s AND resolved_at IS NULL", (farm_id,)).fetchone()["n"]
    health = source_health(conn, farm_id, now)
    problems = [dict(i) for i in issues]
    if quarantine:
        problems.append({"kind": "quarantaine", "title": f"{quarantine} importregels in quarantaine (o.a. onzekere dieridentiteit)"})
    for h in health:
        if h["state"] in ("achterstand", "nog geen gegevens") and h["code"] != "LOKAAL":
            problems.append({"kind": "bron", "title": f"{h['name']}: {h['state']}"})
    return {
        "now": now.isoformat(), "business_date": today_d.isoformat(),
        "urgent": urgent,                                  # nooit afgekapt
        "selection": other[:MAX_NON_URGENT], "hidden_non_urgent": max(0, len(other) - MAX_NON_URGENT),
        "tasks_due": [t for t in tasks if t["due_date"] is None or t["due_date"] <= today_d],
        "tasks_later": [t for t in tasks if t["due_date"] is not None and t["due_date"] > today_d],
        "handled": handled, "retracted_recent": retracted, "data_problems": problems, "sources": health,
        "graph": graph_status(conn, farm_id),
    }
