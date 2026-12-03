"""Eén worker met duurzame opdrachten (tabel job), begrensde retries en checkpoints.

Herstartbaar: een opdracht wordt pas als klaar gemarkeerd in dezelfde transactie als het werk.
Valt de worker halverwege weg, dan wordt de hele transactie teruggedraaid en later opnieuw gedaan.
"""
from __future__ import annotations

import logging
import threading
import time

from . import db, jobs
from .analysis import signals, windows
from .graph import projection

log = logging.getLogger("boerderijbrein.worker")
MAX_ATTEMPTS = 3


def _dispatch(conn, job: dict) -> str:
    kind, farm_id, payload = job["kind"], job["farm_id"], job["payload"] or {}
    if kind == "recompute":
        # Samenvoegen: één herberekening dekt alle wachtende herberekeningen van dit bedrijf.
        conn.execute("""UPDATE job SET done_at=now(), last_error='samengevoegd met opdracht ' || %s
                        WHERE farm_id=%s AND kind='recompute' AND done_at IS NULL AND id<>%s""", (job["id"], farm_id, job["id"]))
        res = windows.compute_windows(conn, farm_id, job["id"])
        return f"vensters: {res}"
    if kind == "project_graph":
        later = conn.execute("""SELECT 1 FROM job WHERE farm_id=%s AND kind IN ('project_graph','recompute') AND done_at IS NULL
                                AND id>%s LIMIT 1""", (farm_id, job["id"])).fetchone()
        if later and not payload.get("analyze"):
            return "overgeslagen: latere projectie staat klaar"
        snap = projection.write_snapshot(conn, farm_id, job["id"])
        msg = f"snapshot v{snap['version']} ({snap['triples']} triples, SHACL {'ok' if snap['conforms'] else 'FOUT'})"
        if payload.get("analyze"):
            res = signals.run_analysis(conn, farm_id, snap["version"])
            jobs.enqueue(conn, farm_id, "project_graph", {"analyze": False, "after": "analyse"})
            msg += f"; analyse: {res['signals']}"
        return msg
    raise ValueError(f"onbekende opdracht {kind}")


def process_one(url: str | None = None) -> bool:
    conn = db.connect(url)
    try:
        with conn.transaction():
            job = conn.execute("""SELECT * FROM job WHERE done_at IS NULL ORDER BY id LIMIT 1 FOR UPDATE SKIP LOCKED""").fetchone()
            if job is None:
                return False
            conn.execute("UPDATE job SET started_at=now(), attempts=attempts+1 WHERE id=%s", (job["id"],))
            try:
                with conn.transaction():   # savepoint: bij fout alleen het werk terugdraaien
                    msg = _dispatch(conn, job)
                conn.execute("UPDATE job SET done_at=now(), last_error=NULL WHERE id=%s", (job["id"],))
                log.info("opdracht %s %s: %s", job["id"], job["kind"], msg[:300])
            except Exception as e:  # noqa: BLE001
                log.exception("opdracht %s mislukt", job["id"])
                failed = job["attempts"] + 1 >= MAX_ATTEMPTS
                conn.execute("UPDATE job SET last_error=%s, done_at=CASE WHEN %s THEN now() ELSE NULL END WHERE id=%s",
                             (f"{e.__class__.__name__}: {e}"[:2000] + (" (opgegeven na max. pogingen)" if failed else ""), failed, job["id"]))
        return True
    finally:
        conn.close()


def run_until_idle(url: str | None = None, max_jobs: int = 200) -> int:
    n = 0
    while n < max_jobs and process_one(url):
        n += 1
    return n


class BackgroundWorker:
    def __init__(self, interval: float = 0.5):
        self.interval = interval
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._run, name="worker", daemon=True)

    def start(self):
        self._t.start()

    def stop(self):
        self._stop.set()

    def _run(self):
        while not self._stop.is_set():
            try:
                if not process_one():
                    self._stop.wait(self.interval)
            except Exception:  # noqa: BLE001 - worker mag niet stoppen door één fout
                log.exception("worker-fout")
                self._stop.wait(2)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    while True:
        if not process_one():
            time.sleep(1)
