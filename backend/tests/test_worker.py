"""Worker: fout halverwege draait alles terug, begrensde retries, geen dubbel resultaat na herstart."""
from boerderijbrein import db, jobs, worker

from .conftest import farm_id


def test_failure_rolls_back_and_retries_bounded(conn, monkeypatch):
    fid = farm_id(conn)
    snaps_before = conn.execute("SELECT count(*) n FROM graph_snapshot WHERE farm_id=%s", (fid,)).fetchone()["n"]
    with db.transaction() as c:
        jid = jobs.enqueue(c, fid, "project_graph", {"analyze": False, "test": True})
    calls = {"n": 0}
    real = worker.projection.write_snapshot

    def flaky(c, f, j):
        calls["n"] += 1
        real(c, f, j)          # werk is half gedaan ...
        raise ConnectionError("netwerk weg")   # ... en dan valt de verbinding weg

    monkeypatch.setattr(worker.projection, "write_snapshot", flaky)
    worker.process_one()
    worker.process_one()
    c2 = db.connect()
    job = c2.execute("SELECT * FROM job WHERE id=%s", (jid,)).fetchone()
    assert job["done_at"] is None and job["attempts"] == 2 and "netwerk weg" in job["last_error"]
    assert c2.execute("SELECT count(*) n FROM graph_snapshot WHERE farm_id=%s", (fid,)).fetchone()["n"] == snaps_before
    monkeypatch.setattr(worker.projection, "write_snapshot", real)
    worker.run_until_idle()
    job = c2.execute("SELECT * FROM job WHERE id=%s", (jid,)).fetchone()
    assert job["done_at"] is not None and job["last_error"] is None
    assert c2.execute("SELECT count(*) n FROM graph_snapshot WHERE farm_id=%s", (fid,)).fetchone()["n"] == snaps_before + 1
    c2.close()


def test_gives_up_after_max_attempts(conn, monkeypatch):
    fid = farm_id(conn)
    with db.transaction() as c:
        jid = jobs.enqueue(c, fid, "onbekende_opdracht", {})
    for _ in range(worker.MAX_ATTEMPTS):
        worker.process_one()
    c2 = db.connect()
    job = c2.execute("SELECT * FROM job WHERE id=%s", (jid,)).fetchone()
    assert job["done_at"] is not None and job["attempts"] == worker.MAX_ATTEMPTS and "opgegeven" in job["last_error"]
    c2.close()
