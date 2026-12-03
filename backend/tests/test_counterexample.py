"""Tegenvoorbeeld §7: schijnbaar inhoudelijk signaal blijkt onvolledige import; intrekken met historie."""
from boerderijbrein import db, worker
from boerderijbrein.analysis.signals import inspect_signal
from boerderijbrein.importer.pipeline import import_file
from boerderijbrein.seed import scenario as S
from boerderijbrein.services.demo import DEMO_DIR

from .conftest import farm_id


def test_inspection_then_supplement_retracts_with_history(conn):
    fid = farm_id(conn)
    s = conn.execute("SELECT * FROM signal WHERE title LIKE '%%voergroep Midden%%'").fetchone()
    assert s["status"] == "actief"
    insp = inspect_signal(conn, fid, s["id"])
    assert insp["data_problem_suspected"] is True and "melkunit B" in insp["verdict"]
    noord = conn.execute("SELECT * FROM signal WHERE title LIKE '%%voergroep Noord%%'").fetchone()
    assert inspect_signal(conn, fid, noord["id"])["data_problem_suspected"] is False

    with db.transaction() as c:
        res = import_file(c, fid, "09_melkingen_aanvulling.csv", (DEMO_DIR / "09_melkingen_aanvulling.csv").read_bytes())
    rep = res["report"]["aantallen"]
    assert rep["nieuw"] == 38 and rep["dubbel"] == 50 and rep["correctie"] == 1
    assert list(res["report"]["nagekomen_dagen"]) == [S.d(S.ARTIFACT_DAY).isoformat()]
    worker.run_until_idle()

    c2 = db.connect()
    s2 = c2.execute("SELECT * FROM signal WHERE id=%s", (s["id"],)).fetchone()
    assert s2["status"] == "ingetrokken" and "onvolledige levering" in s2["retract_reason"]
    revs = c2.execute("SELECT status FROM signal_revision WHERE signal_id=%s ORDER BY revision", (s["id"],)).fetchall()
    assert [r["status"] for r in revs][-1] == "ingetrokken" and len(revs) >= 2      # historie bewaard
    assert c2.execute("SELECT count(*) n FROM evidence WHERE signal_id=%s", (s["id"],)).fetchone()["n"] > 0
    issues = {r["kind"] for r in c2.execute("SELECT kind FROM data_issue WHERE farm_id=%s", (fid,))}
    assert {"nagekomen_gegevens", "signaal_door_gegevensprobleem"} <= issues
    # Het echte Noord-signaal blijft staan met dezelfde tellingen
    n2 = c2.execute("SELECT * FROM signal WHERE id=%s", (noord["id"],)).fetchone()
    assert n2["status"] == "actief" and n2["analysis"]["counts"]["deviating"] == 12
    c2.close()
