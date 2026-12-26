"""HTTP-API (FastAPI). Iedere aanvraag is gebonden aan één gebruiker, rol en bedrijf.

Demo-authenticatie: header 'X-Gebruiker: <token>'. NIET geschikt voor productie (zie backlog).
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import date, datetime
from typing import Annotated

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import config, db, jobs, llm, timeutil
from .analysis import energy
from .analysis.signals import inspect_signal, retract_signal
from .graph import queries
from .graph.projection import load_snapshot
from .importer.contract import SUPPORT_LABELS
from .importer.pipeline import ImportRejected, import_file
from .importer.profiles import PROFILES
from .importer.registry import ADAPTERS
from .services import dossier, questions, tasks, today
from .services.tasks import TaskError

log = logging.getLogger("boerderijbrein.api")
FRONTEND = config.ROOT / "frontend" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.migrate()
    w = None
    if config.settings.run_worker_in_api:
        from .worker import BackgroundWorker
        w = BackgroundWorker()
        w.start()
    yield
    if w:
        w.stop()


app = FastAPI(title="Nelis Boerderijbrein (prototype, synthetische gegevens)", lifespan=lifespan)

WRITE_ROLES = {"eigenaar", "medewerker"}


class User(BaseModel):
    id: int
    farm_id: int
    name: str
    role: str
    farm_name: str


def current_user(x_gebruiker: Annotated[str | None, Header()] = None) -> User:
    if not x_gebruiker:
        raise HTTPException(401, "Niet ingelogd")
    with db.connect() as conn:
        r = conn.execute("""SELECT u.id, u.farm_id, u.name, u.role, f.name AS farm_name FROM app_user u JOIN farm f ON f.id=u.farm_id
                            WHERE u.token=%s""", (x_gebruiker,)).fetchone()
    if r is None:
        raise HTTPException(401, "Onbekende gebruiker")
    return User(**r)


def writer(user: User = Depends(current_user)) -> User:
    if user.role not in WRITE_ROLES:
        raise HTTPException(403, "Deze rol mag alleen lezen")
    return user


def owner(user: User = Depends(current_user)) -> User:
    if user.role != "eigenaar":
        raise HTTPException(403, "Alleen de eigenaar mag dit")
    return user


UserDep = Annotated[User, Depends(current_user)]
WriterDep = Annotated[User, Depends(writer)]
OwnerDep = Annotated[User, Depends(owner)]


def _tx():
    return db.transaction()


# ------------------------------------------------------------------ algemeen

@app.get("/api/me")
def me(user: UserDep):
    with db.connect() as conn:
        users = conn.execute("SELECT id, name, role FROM app_user WHERE farm_id=%s ORDER BY id", (user.farm_id,)).fetchall()
    return {"user": user, "users": users, "now": timeutil.now(), "demo_clock": config.settings.demo_now is not None,
            "llm": config.settings.llm_provider, "synthetic": True}


@app.get("/api/today")
def get_today(user: UserDep):
    with db.connect() as conn:
        return today.today(conn, user.farm_id)


# ------------------------------------------------------------------ dieren

@app.get("/api/animals")
def animals(user: UserDep, q: str = ""):
    with db.connect() as conn:
        return dossier.search(conn, user.farm_id, q[:50])


@app.get("/api/animals/{animal_id}")
def animal(animal_id: int, user: UserDep, known_at: datetime | None = None):
    if known_at is not None and known_at.tzinfo is None:
        known_at = known_at.replace(tzinfo=timeutil.FARM_TZ)
    with db.connect() as conn:
        d = dossier.detail(conn, user.farm_id, animal_id, known_at)
    if d is None:
        raise HTTPException(404, "Dier niet gevonden")
    return d


@app.get("/api/animals/{animal_id}/export", response_class=PlainTextResponse)
def animal_export(animal_id: int, user: UserDep):
    with db.connect() as conn:
        d = dossier.detail(conn, user.farm_id, animal_id)
    if d is None:
        raise HTTPException(404, "Dier niet gevonden")
    return PlainTextResponse(dossier.export_markdown(d), headers={"Content-Disposition": f'attachment; filename="dossier-{animal_id}.md"'})


class NoteIn(BaseModel):
    text: str = Field(max_length=2000)
    confirmed: bool = True


@app.post("/api/notes/resolve")
def note_resolve(body: NoteIn, user: WriterDep):
    with db.connect() as conn:
        return dossier.resolve_mention(conn, user.farm_id, body.text)


@app.post("/api/animals/{animal_id}/notes")
def add_note(animal_id: int, body: NoteIn, user: WriterDep):
    try:
        with _tx() as conn:
            return dossier.add_note(conn, user.farm_id, animal_id, user.id, body.text, body.confirmed)
    except ValueError as e:
        raise HTTPException(400, str(e))


# ------------------------------------------------------------------ signalen

@app.get("/api/signals")
def signals(user: UserDep, status: str = "actief"):
    with db.connect() as conn:
        return conn.execute("""SELECT id, kind, title, status, urgency, reference_date, retract_reason, rule_id FROM signal
                               WHERE farm_id=%s AND (%s='alle' OR status=%s) ORDER BY id DESC""",
                            (user.farm_id, status, status)).fetchall()


@app.get("/api/signals/{signal_id}")
def signal(signal_id: int, user: UserDep):
    with db.connect() as conn:
        s = conn.execute("SELECT * FROM signal WHERE id=%s AND farm_id=%s", (signal_id, user.farm_id)).fetchone()
        if s is None:
            raise HTTPException(404, "Signaal niet gevonden")
        rev = conn.execute("SELECT max(revision) AS r FROM signal_revision WHERE signal_id=%s", (signal_id,)).fetchone()["r"]
        s["evidence"] = conn.execute("SELECT * FROM evidence WHERE signal_id=%s AND revision=%s ORDER BY id", (signal_id, rev)).fetchall()
        s["revisions"] = conn.execute("SELECT revision, created_at, status, note FROM signal_revision WHERE signal_id=%s ORDER BY revision",
                                      (signal_id,)).fetchall()
        s["tasks"] = conn.execute("SELECT id, title, status FROM task WHERE signal_id=%s ORDER BY id", (signal_id,)).fetchall()
        s["explanation_view"] = llm.explain_signal(conn, user.farm_id, s)
        ids = s["analysis"].get("deviating_animals") or ([s["analysis"]["animal_id"]] if s["analysis"].get("animal_id") else [])
        ex = [e["animal_id"] for e in s["analysis"].get("excluded_animals", [])]
        rows = conn.execute("""SELECT a.id, a.display_name, (SELECT value FROM animal_identifier i WHERE i.animal_id=a.id
                               AND i.scheme='stalnummer' AND i.valid_to IS NULL LIMIT 1) AS stall FROM animal a WHERE a.id = ANY(%s)""",
                            (ids + ex,)).fetchall()
        names = {r["id"]: r for r in rows}
        s["animals"] = [names[i] for i in ids if i in names]
        s["excluded_view"] = [{**e, **names.get(e["animal_id"], {})} for e in s["analysis"].get("excluded_animals", [])]
        if s["kind"] != "individueel":
            s["evidence_windows"] = conn.execute(
                """SELECT w.id, w.animal_id, w.ratio, w.baseline_mean, w.window_mean, w.window_from, w.window_to, w.baseline_from,
                          w.baseline_to FROM observation_window w JOIN evidence e ON e.ref_table='observation_window' AND e.ref_id=w.id
                   WHERE e.signal_id=%s AND e.revision=%s ORDER BY w.ratio""", (signal_id, rev)).fetchall()
        else:
            s["evidence_windows"] = conn.execute(
                """SELECT w.* FROM observation_window w JOIN evidence e ON e.ref_table='observation_window' AND e.ref_id=w.id
                   WHERE e.signal_id=%s AND e.revision=%s""", (signal_id, rev)).fetchall()
        # V7/V8 rechtstreeks uit de kennisgraaf
        meta, g = load_snapshot(conn, user.farm_id)
        if g is not None:
            from .graph.projection import iri
            sig_iri = iri(user.farm_id, "signaal", signal_id)
            s["graph"] = {"snapshot": meta["version"], "checkpoint": meta["checkpoint_job_id"],
                          "evidence": queries.run(g, "bewijs_bij_signaal", signal=sig_iri),
                          "tasks": queries.run(g, "taken_en_uitkomsten", signal=sig_iri)}
    return s


@app.post("/api/signals/{signal_id}/seen")
def signal_seen(signal_id: int, user: WriterDep):
    with _tx() as conn:
        conn.execute("UPDATE signal SET workflow_status='gezien' WHERE id=%s AND farm_id=%s", (signal_id, user.farm_id))
    return {"ok": True}


@app.get("/api/signals/{signal_id}/inspect")
def signal_inspect(signal_id: int, user: UserDep):
    with db.connect() as conn:
        res = inspect_signal(conn, user.farm_id, signal_id)
    if res.get("error"):
        raise HTTPException(404, res["error"])
    return res


class RetractIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500)
    data_problem: bool = True


@app.post("/api/signals/{signal_id}/retract")
def signal_retract(signal_id: int, body: RetractIn, user: OwnerDep):
    with _tx() as conn:
        s = conn.execute("SELECT * FROM signal WHERE id=%s AND farm_id=%s", (signal_id, user.farm_id)).fetchone()
        if s is None:
            raise HTTPException(404, "Signaal niet gevonden")
        issue = {"kind": "signaal_door_gegevensprobleem", "key": f"signaal-ingetrokken:{signal_id}",
                 "title": f"{s['title']} — door gebruiker ingetrokken als gegevensprobleem", "details": {"reason": body.reason}} \
            if body.data_problem else None
        retract_signal(conn, user.farm_id, signal_id, f"Ingetrokken door {user.name}: {body.reason}", issue)
        jobs.enqueue(conn, user.farm_id, "project_graph", {"analyze": False, "reason": "intrekking"})
    return {"ok": True}


@app.post("/api/signals/{signal_id}/task-draft")
def task_draft(signal_id: int, user: WriterDep):
    try:
        with _tx() as conn:
            t = tasks.draft_from_signal(conn, user.farm_id, signal_id, user.id)
            return tasks.task_detail(conn, user.farm_id, t["id"])
    except TaskError as e:
        raise HTTPException(400, str(e))


# ------------------------------------------------------------------ taken

@app.get("/api/tasks")
def list_tasks(user: UserDep, alle: bool = False):
    with db.connect() as conn:
        return tasks.list_tasks(conn, user.farm_id, alle)


@app.get("/api/tasks/{task_id}")
def get_task(task_id: int, user: UserDep):
    try:
        with db.connect() as conn:
            return tasks.task_detail(conn, user.farm_id, task_id)
    except TaskError as e:
        raise HTTPException(404, str(e))


class TaskNew(BaseModel):
    title: str = Field(max_length=200)
    animal_ids: list[int] = []
    due_date: date | None = None
    owner_user_id: int | None = None


@app.post("/api/tasks")
def new_task(body: TaskNew, user: WriterDep):
    try:
        with _tx() as conn:
            t = tasks.create_manual(conn, user.farm_id, user.id, body.title, body.animal_ids, body.due_date, body.owner_user_id)
            return tasks.task_detail(conn, user.farm_id, t["id"])
    except TaskError as e:
        raise HTTPException(400, str(e))


class ConfirmIn(BaseModel):
    owner_user_id: int | None = None
    due_date: date | None = None


@app.post("/api/tasks/{task_id}/confirm")
def confirm_task(task_id: int, body: ConfirmIn, user: WriterDep):
    try:
        with _tx() as conn:
            tasks.confirm(conn, user.farm_id, task_id, user.id, body.owner_user_id, body.due_date)
            return tasks.task_detail(conn, user.farm_id, task_id)
    except TaskError as e:
        raise HTTPException(400, str(e))


class TransitionIn(BaseModel):
    to: str
    note: str | None = Field(default=None, max_length=1000)
    owner_user_id: int | None = None
    due_date: date | None = None


@app.post("/api/tasks/{task_id}/status")
def task_status(task_id: int, body: TransitionIn, user: WriterDep):
    try:
        with _tx() as conn:
            tasks.transition(conn, user.farm_id, task_id, user.id, body.to, body.note, body.owner_user_id, body.due_date)
            return tasks.task_detail(conn, user.farm_id, task_id)
    except TaskError as e:
        raise HTTPException(400, str(e))


class OutcomeIn(BaseModel):
    text: str = Field(max_length=2000)
    close: bool = True


@app.post("/api/tasks/{task_id}/outcome")
def task_outcome(task_id: int, body: OutcomeIn, user: WriterDep):
    try:
        with _tx() as conn:
            tasks.record_outcome(conn, user.farm_id, task_id, user.id, body.text, close=body.close)
            return tasks.task_detail(conn, user.farm_id, task_id)
    except TaskError as e:
        raise HTTPException(400, str(e))


# ------------------------------------------------------------------ gegevensbronnen en import

@app.get("/api/sources")
def sources(user: UserDep):
    from .analysis.coverage import source_health
    with db.connect() as conn:
        health = source_health(conn, user.farm_id, timeutil.now())
        runs = conn.execute("""SELECT r.id, r.filename, r.status, r.started_at, r.profile_id, r.report->'samenvatting' AS samenvatting,
                               s.name AS source_name FROM import_run r JOIN source s ON s.id=r.source_id WHERE r.farm_id=%s
                               ORDER BY r.id DESC LIMIT 50""", (user.farm_id,)).fetchall()
        issues = conn.execute("SELECT * FROM data_issue WHERE farm_id=%s ORDER BY id DESC", (user.farm_id,)).fetchall()
        graph = today.graph_status(conn, user.farm_id)
    return {"sources": health, "imports": runs, "issues": issues, "graph": graph,
            "adapters": [a.to_dict() for a in ADAPTERS.values()], "support_levels": SUPPORT_LABELS,
            "profiles": [{"id": k, "label": v["label"], "source_code": v["source_code"], "required": v["required"],
                          "optional": v["optional"], "icar": v.get("icar")} for k, v in PROFILES.items()]}


@app.get("/api/imports/{run_id}")
def import_run(run_id: int, user: UserDep):
    with db.connect() as conn:
        r = conn.execute("SELECT * FROM import_run WHERE id=%s AND farm_id=%s", (run_id, user.farm_id)).fetchone()
        if r is None:
            raise HTTPException(404, "Import niet gevonden")
        r["quarantine"] = conn.execute("SELECT row_number, raw, reason FROM quarantine_row WHERE import_run_id=%s ORDER BY row_number LIMIT 200",
                                       (run_id,)).fetchall()
    return r


@app.post("/api/imports")
async def upload(user: OwnerDep, file: UploadFile = File(...), profile_id: str | None = Form(default=None)):
    content = await file.read()
    try:
        with _tx() as conn:
            res = import_file(conn, user.farm_id, file.filename or "upload.csv", content, profile_id or None, user.id)
    except ImportRejected as e:
        raise HTTPException(400, str(e))
    return res


# ------------------------------------------------------------------ energie (alleen advies; er is geen schakelroute)

def _buffer(buffer: int) -> int:
    if buffer not in energy.BUFFERS:
        raise HTTPException(400, f"Kies een buffer van {', '.join(map(str, energy.BUFFERS))} kWh")
    return buffer


@app.get("/api/energie")
def energy_overview(user: UserDep, buffer: int = 40):
    with db.connect() as conn:
        r = energy.overview(conn, user.farm_id, _buffer(buffer))
    if r is None:
        raise HTTPException(404, "Nog geen energiegegevens ingelezen")
    return r


@app.get("/api/energie/dag")
def energy_day(user: UserDep, dag: date, buffer: int = 40):
    with db.connect() as conn:
        r = energy.day_detail(conn, user.farm_id, dag, _buffer(buffer))
    if r is None:
        raise HTTPException(404, "Van deze dag zijn geen energiegegevens")
    return r


# ------------------------------------------------------------------ kennis en vragen

@app.get("/api/protocols")
def protocols(user: UserDep, valid_at: date | None = None):
    at = valid_at or timeutil.business_date(timeutil.now())
    with db.connect() as conn:
        rows = conn.execute("SELECT * FROM protocol WHERE farm_id=%s ORDER BY code, version", (user.farm_id,)).fetchall()
    for r in rows:
        r["valid_now"] = r["valid_from"] <= at and (r["valid_to"] is None or r["valid_to"] >= at)
    return rows


@app.get("/api/questions")
def question_list(user: UserDep):
    return questions.QUESTIONS


class QuestionIn(BaseModel):
    params: dict[str, str] = {}


@app.post("/api/questions/{qid}")
def question(qid: str, body: QuestionIn, user: UserDep):
    if qid not in {q["id"] for q in questions.QUESTIONS}:
        raise HTTPException(404, "Onbekende vraag")
    try:
        with db.connect() as conn:
            return questions.answer(conn, user.farm_id, qid, {k: v[:30] for k, v in body.params.items()})
    except (KeyError, ValueError) as e:
        raise HTTPException(400, f"Ongeldige invoer: {e}")


@app.get("/api/graph/status")
def graph_status(user: UserDep):
    with db.connect() as conn:
        return today.graph_status(conn, user.farm_id)


# ------------------------------------------------------------------ frontend

if FRONTEND.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise HTTPException(404)
        return FileResponse(FRONTEND / "index.html")
