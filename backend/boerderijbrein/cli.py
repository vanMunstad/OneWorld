"""Beheeropdrachten. Gebruik: python -m boerderijbrein.cli <opdracht>"""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

from . import db, worker
from .importer.pipeline import import_file
from .services import demo


def main(argv=None):
    p = argparse.ArgumentParser(prog="boerderijbrein")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("migrate", help="databasemigraties uitvoeren")
    d = sub.add_parser("demo", help="database LEEGMAKEN en synthetische demo laden")
    d.add_argument("--alles", action="store_true", help="ook melkingen (05) en aanvulling (09) importeren")
    d.add_argument("--met-melkingen", action="store_true", help="ook melkingen (05) importeren, niet de aanvulling")
    i = sub.add_parser("import", help="bestand importeren voor een bedrijf")
    i.add_argument("bestand")
    i.add_argument("--bedrijf", default="NELIS-DEMO")
    i.add_argument("--profiel")
    sub.add_parser("worker", help="openstaande opdrachten verwerken en stoppen")
    sub.add_parser("graaf-herbouw", help="graaf opnieuw opbouwen uit PostgreSQL")
    a = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if a.cmd == "migrate":
        print("toegepast:", db.migrate() or "niets nieuw")
    elif a.cmd == "demo":
        files = demo.DEFAULT_FILES + (["05", "09"] if a.alles else ["05"] if a.met_melkingen else [])
        res = demo.load_demo(files)
        print(json.dumps(res, indent=1, ensure_ascii=False))
    elif a.cmd == "import":
        path = Path(a.bestand)
        with db.transaction() as conn:
            fid = conn.execute("SELECT id FROM farm WHERE code=%s", (a.bedrijf,)).fetchone()["id"]
            res = import_file(conn, fid, path.name, path.read_bytes(), a.profiel)
        print("\n".join(res["report"]["samenvatting"]))
        print("opdrachten verwerkt:", worker.run_until_idle())
    elif a.cmd == "worker":
        print("opdrachten verwerkt:", worker.run_until_idle())
    elif a.cmd == "graaf-herbouw":
        from . import jobs
        with db.transaction() as conn:
            for f in conn.execute("SELECT id FROM farm").fetchall():
                jobs.enqueue(conn, f["id"], "project_graph", {"analyze": False, "reason": "handmatige herbouw"})
        print("opdrachten verwerkt:", worker.run_until_idle())


if __name__ == "__main__":
    main()
