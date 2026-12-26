"""Neemt de echte API-antwoorden op voor de mobiele offline-demo (alleen synthetische demogegevens).

Draait de route twee keer tegen een aparte database en slaat per toestand alle GET-antwoorden op die de app
gebruikt, plus de antwoorden op de POST-stappen. Gelijke antwoorden worden één keer bewaard.
Toestanden: s0 (vóór melkimport) en m<t><a>: t = taakstap 0..3 (geen, voorstel, bevestigd, afgerond),
a = aanvulling 09 ingelezen (0/1).

Gebruik: cd backend && PYTHONPATH=. ../.venv/bin/python ../scripts/offline_snapshot.py <uitvoer.json>
"""
import hashlib
import json
import os
import sys
import tempfile

os.environ["DATABASE_URL"] = os.environ.get("OFFLINE_DATABASE_URL", "postgresql://boer@localhost:55432/boerderijbrein_test")
os.environ["RAW_DIR"] = tempfile.mkdtemp(prefix="nb-offline-")
os.environ["DEMO_NOW"] = "2026-11-30T09:00:00+01:00"
os.environ["LLM_PROVIDER"] = "off"
os.environ["RUN_WORKER_IN_API"] = "0"

from boerderijbrein import config  # noqa: E402

config.reload()
from fastapi.testclient import TestClient  # noqa: E402

from boerderijbrein import worker  # noqa: E402
from boerderijbrein.api import app  # noqa: E402
from boerderijbrein.services import demo  # noqa: E402

H = {"X-Gebruiker": "demo-eigenaar"}
DEMO_DIR = demo.DEMO_DIR
blobs: dict[str, object] = {}
states: dict[str, dict[str, str]] = {}
posts: dict[str, str] = {}


def keep(obj) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False)
    h = hashlib.sha1(raw.encode()).hexdigest()[:12]
    blobs[h] = obj
    return h


def get(c, path):
    r = c.get("/api" + path, headers=H)
    return keep({"status": r.status_code, "body": r.json() if r.headers.get("content-type", "").startswith("application/json") else r.text})


_energy: dict[str, str] = {}


def energy_paths(c) -> dict[str, str]:
    """Energie verandert niet binnen de demoroute: één keer opnemen, in elke toestand gebruiken."""
    if not _energy:
        base = c.get("/api/energie", headers=H).json()
        for b in base["buffers"]:
            _energy[f"GET /energie?buffer={b}"] = get(c, f"/energie?buffer={b}")
            for d in base["days"]:
                p = f"/energie/dag?dag={d['date']}&buffer={b}"
                _energy["GET " + p] = get(c, p)
    return _energy


def capture(c, key):
    worker.run_until_idle()
    m: dict[str, str] = {}
    for p in ["/me", "/today", "/sources", "/tasks?alle=false", "/tasks?alle=true", "/animals?q=", "/questions"]:
        m["GET " + p] = get(c, p)
    m.update(energy_paths(c))
    for a in c.get("/api/animals?q=", headers=H).json():
        m[f"GET /animals/{a['id']}"] = get(c, f"/animals/{a['id']}")
    sig_ids = set()
    for k in ("urgent", "selection", "handled", "retracted_recent"):
        sig_ids |= {s["id"] for s in c.get("/api/today", headers=H).json().get(k, [])}
    for a in c.get("/api/animals?q=", headers=H).json():
        if a["open_signals"]:
            sig_ids |= {s["id"] for s in c.get(f"/api/animals/{a['id']}", headers=H).json()["signals"]}
    for sid in sorted(sig_ids):
        m[f"GET /signals/{sid}"] = get(c, f"/signals/{sid}")
        m[f"GET /signals/{sid}/inspect"] = get(c, f"/signals/{sid}/inspect")
    for t in c.get("/api/tasks?alle=true", headers=H).json():
        m[f"GET /tasks/{t['id']}"] = get(c, f"/tasks/{t['id']}")
    for r in c.get("/api/sources", headers=H).json()["imports"]:
        m[f"GET /imports/{r['id']}"] = get(c, f"/imports/{r['id']}")
    defaults = {"groep": "NOORD", "stalnummer": "381", "datum": "2026-11-29"}
    for q in c.get("/api/questions", headers=H).json():
        params = {p: defaults[p] for p in q["params"]}
        r = c.post(f"/api/questions/{q['id']}", headers=H, json={"params": params})
        m[f"POST /questions/{q['id']}"] = keep({"status": r.status_code, "body": r.json()})
    states[key] = m
    print("opgenomen:", key, len(m), "antwoorden", file=sys.stderr)


def post(c, name, path, **kw):
    r = c.post("/api" + path, headers=H, **kw)
    assert r.status_code == 200, (path, r.status_code, r.text)
    worker.run_until_idle()
    return r.json()


def upload(c, fname):
    p = DEMO_DIR / fname
    return post(c, fname, "/imports", files={"file": (fname, p.read_bytes(), "text/csv")})


def noord(c):
    return next(s["id"] for s in c.get("/api/today", headers=H).json()["selection"] if "Noord" in s["title"])


def task_steps(c, suffix):
    sid = noord(c)
    posts[f"draft {suffix}"] = keep(post(c, "draft", f"/signals/{sid}/task-draft"))
    capture(c, f"m1{suffix}")
    tid = blobs[posts[f"draft {suffix}"]]["id"]
    users = c.get("/api/me", headers=H).json()["users"]
    mw = next(u["id"] for u in users if u["name"].startswith("Medewerker"))
    posts[f"confirm {suffix}"] = keep(post(c, "confirm", f"/tasks/{tid}/confirm", json={"owner_user_id": mw, "due_date": "2026-11-30"}))
    capture(c, f"m2{suffix}")
    posts[f"outcome {suffix}"] = keep(post(c, "outcome", f"/tasks/{tid}/outcome",
                                           json={"text": "Voerhek om 14:00 al leeg; nieuwe partij snijmaïs wordt slecht opgenomen.", "close": True}))
    capture(c, f"m3{suffix}")
    return sid, tid


def main(out):
    files = {k: v for k, v in demo.generate(DEMO_DIR).items()}
    f05, f09 = files["05"].name, files["09"].name
    # Route A: melk → taak → aanvulling
    demo.load_demo()
    with TestClient(app) as c:
        capture(c, "s0")
        posts["import 05"] = keep(upload(c, f05))
        capture(c, "m00")
        sid, tid = task_steps(c, "0")
        posts["import 09"] = keep(upload(c, f09))
        capture(c, "m31")
    # Route B: melk → aanvulling → taak
    demo.load_demo()
    with TestClient(app) as c:
        upload(c, f05)
        upload(c, f09)
        capture(c, "m01")
        task_steps(c, "1")
    data = {"note": "Opgenomen antwoorden van de echte API op SYNTHETISCHE demogegevens.",
            "files": {"05": f05, "09": f09}, "noord_signal": sid, "task": tid,
            "states": states, "posts": posts, "blobs": blobs}
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
    print("blobs:", len(blobs), "bytes:", os.path.getsize(out), file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1])
