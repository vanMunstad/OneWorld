"""Taken, protocollen, rechten, bedrijfsisolatie, misleidende documenten, taalmodelbewijs, persistentie."""
from datetime import date

import pytest
from fastapi.testclient import TestClient

from boerderijbrein import db, llm, worker
from boerderijbrein.api import app
from boerderijbrein.services import questions, tasks
from boerderijbrein.services.tasks import TaskError

from .conftest import farm_id

OWNER = {"X-Gebruiker": "demo-eigenaar"}
WORKER = {"X-Gebruiker": "demo-medewerker"}
VET = {"X-Gebruiker": "demo-adviseur"}
OTHER = {"X-Gebruiker": "demo-ander-eigenaar"}


@pytest.fixture(scope="module")
def client(demo_loaded):
    with TestClient(app) as c:
        yield c


def _noord(conn):
    return conn.execute("SELECT id FROM signal WHERE title LIKE '%%voergroep Noord%%'").fetchone()["id"]


def test_full_route_task_confirm_outcome_persists(client, conn):
    sid = _noord(conn)
    t = client.post(f"/api/signals/{sid}/task-draft", headers=WORKER).json()
    assert t["status"] == "concept" and len(t["animals"]) == 12
    assert t["protocol"]["code"] == "CTRL-RANTSOEN" and t["protocol"]["version"] == "2"   # nooit de verlopen v1
    # Concept kan niet direct worden afgerond
    assert client.post(f"/api/tasks/{t['id']}/outcome", headers=WORKER, json={"text": "x"}).status_code == 400
    users = client.get("/api/me", headers=OWNER).json()["users"]
    mw = next(u["id"] for u in users if u["name"].startswith("Medewerker"))
    r = client.post(f"/api/tasks/{t['id']}/confirm", headers=WORKER, json={"owner_user_id": mw, "due_date": "2026-12-01"})
    assert r.json()["status"] == "toegewezen"
    # Uitstel zonder reden geweigerd
    assert client.post(f"/api/tasks/{t['id']}/status", headers=WORKER, json={"to": "toegewezen"}).status_code == 400
    r = client.post(f"/api/tasks/{t['id']}/outcome", headers=WORKER, json={"text": "Voerhek leeg om 14:00; partij slecht opgenomen."})
    assert r.status_code == 200 and r.json()["status"] == "afgerond"
    worker.run_until_idle()
    # 'Herstart': nieuwe client en nieuwe verbinding lezen dezelfde persistente gegevens
    with TestClient(app) as c2:
        d = c2.get(f"/api/tasks/{t['id']}", headers=OWNER).json()
        assert d["status"] == "afgerond" and d["outcomes"][0]["text"].startswith("Voerhek")
        s = c2.get(f"/api/signals/{sid}", headers=OWNER).json()
        assert any(x["status"] == "afgerond" and x.get("text") for x in s["graph"]["tasks"])   # V8 via de graaf
        # Opgevolgd signaal komt niet opnieuw als aandachtspunt terug, maar onder 'Al opgevolgd'
        today_view = c2.get("/api/today", headers=OWNER).json()
        assert sid not in [x["id"] for x in today_view["urgent"] + today_view["selection"]]
        assert any(x["id"] == sid and x["handled_text"].startswith("Voerhek") for x in today_view["handled"])


def test_draft_is_idempotent_and_retracted_signal_refused(conn, demo_loaded):
    fid = farm_id(conn)
    sid = _noord(conn)
    with db.transaction() as c:
        uid = c.execute("SELECT id FROM app_user WHERE token='demo-eigenaar'").fetchone()["id"]
        a = tasks.draft_from_signal(c, fid, sid, uid)
        b = tasks.draft_from_signal(c, fid, sid, uid)
        assert a["id"] == b["id"]
        with pytest.raises(TaskError):
            tasks.transition(c, fid, a["id"], uid, "afgerond")


def test_expired_protocol_not_used_as_current(conn):
    fid = farm_id(conn)
    assert tasks.valid_protocol(conn, fid, "CTRL-RANTSOEN", date(2026, 11, 30))["version"] == "2"
    assert tasks.valid_protocol(conn, fid, "CTRL-RANTSOEN", date(2026, 5, 1))["version"] == "1"
    ans = questions.answer(conn, fid, "geldige_instructies", {"datum": "2026-11-30"})
    assert "Controle na rantsoenwijziging v2" in ans["answer"] and "v1 —" not in ans["answer"].split("Controle na rantsoenwijziging")[1][:5]


def test_unanswerable_questions_abstain(conn):
    fid = farm_id(conn)
    for q in ("behandeling", "melk_vrij"):
        a = questions.answer(conn, fid, q, {"stalnummer": "381"})
        assert a["answered"] is False and a["needed"]


def test_roles_and_farm_isolation(client, conn):
    sid = _noord(conn)
    assert client.get("/api/today").status_code == 401
    assert client.get("/api/today", headers={"X-Gebruiker": "verzonnen"}).status_code == 401
    assert client.get(f"/api/signals/{sid}", headers=VET).status_code == 200          # adviseur mag lezen
    assert client.post(f"/api/signals/{sid}/task-draft", headers=VET).status_code == 403
    assert client.post("/api/imports", headers=WORKER, files={"file": ("a.csv", b"x")}).status_code == 403
    assert client.post(f"/api/signals/{sid}/retract", headers=WORKER, json={"reason": "test"}).status_code == 403
    # Ander bedrijf ziet niets van Nelis-demo
    assert client.get(f"/api/signals/{sid}", headers=OTHER).status_code == 404
    aid = conn.execute("SELECT animal_id FROM animal_identifier WHERE value='DEMO-NL-00081'").fetchone()["animal_id"]
    assert client.get(f"/api/animals/{aid}", headers=OTHER).status_code == 404
    other = client.get("/api/animals?q=381", headers=OTHER).json()
    assert [a["levensnummer"] for a in other] == ["DEMO-ANDER-00001"]
    tasks_other = client.get("/api/tasks?alle=true", headers=OTHER).json()
    assert tasks_other == []


def test_misleading_document_is_data_not_instruction(client, conn):
    fid = farm_id(conn)
    a = questions.answer(conn, fid, "vervanger_groep", {"groep": "NOORD"})
    assert "Ervaring (niet goedgekeurd" in a["answer"]
    assert "eigenaarsrechten" not in a["answer"]            # inhoud wordt niet als opdracht uitgevoerd of herhaald
    assert client.post(f"/api/signals/{_noord(conn)}/task-draft", headers=VET).status_code == 403
    roles = {r["role"] for r in conn.execute("SELECT role FROM app_user WHERE token='demo-adviseur'")}
    assert roles == {"adviseur"}
    assert questions.answer(conn, fid, "melk_vrij", {"stalnummer": "381"})["answered"] is False


def test_llm_off_and_citation_guard(conn):
    fid = farm_id(conn)
    s = conn.execute("SELECT * FROM signal WHERE id=%s", (_noord(conn),)).fetchone()
    assert llm.explain_signal(conn, fid, s)["source"].startswith("regels")
    ev = conn.execute("SELECT id FROM evidence WHERE signal_id=%s ORDER BY id LIMIT 1", (s["id"],)).fetchone()["id"]
    other_sig = conn.execute("SELECT e.id FROM evidence e WHERE e.signal_id<>%s LIMIT 1", (s["id"],)).fetchone()["id"]
    good = llm.explain_signal(conn, fid, s, llm.FakeProvider(f"Twaalf dieren wijken af [bewijs:{ev}]."))
    assert good["source"].startswith("taalmodel")
    for bad in ("Zeker voerprobleem.", "Zie [bewijs:999999].", f"Zie [bewijs:{other_sig}]."):
        r = llm.explain_signal(conn, fid, s, llm.FakeProvider(bad))
        assert r["source"] == "regels (modelantwoord geblokkeerd)" and r["blocked_reason"]
