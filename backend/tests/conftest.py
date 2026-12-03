"""Testopzet: aparte database (boerderijbrein_test), synthetische demo via de echte importcode."""
import os
import tempfile

import pytest

os.environ.setdefault("TEST_DATABASE_URL", "postgresql://boer@localhost:55432/boerderijbrein_test")
os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]
os.environ["RAW_DIR"] = tempfile.mkdtemp(prefix="nb-raw-")
os.environ["DEMO_NOW"] = "2026-11-30T09:00:00+01:00"
os.environ["LLM_PROVIDER"] = "off"
os.environ["RUN_WORKER_IN_API"] = "0"

from boerderijbrein import config  # noqa: E402

config.reload()

from boerderijbrein import db  # noqa: E402
from boerderijbrein.services import demo  # noqa: E402


@pytest.fixture(scope="module")
def demo_loaded():
    """Demo met stallijst, groepen, rantsoenen, gebeurtenissen, herkauwen, sensor, correctie én melkingen (05).
    Zonder de aanvulling (09): het Midden-tegenvoorbeeld is dan nog actief."""
    return demo.load_demo(demo.DEFAULT_FILES + ["05"])


@pytest.fixture
def conn(demo_loaded):
    c = db.connect()
    yield c
    c.rollback()
    c.close()


def farm_id(conn, code="NELIS-DEMO"):
    return conn.execute("SELECT id FROM farm WHERE code=%s", (code,)).fetchone()["id"]


def animal_by_lev(conn, lev):
    return conn.execute("SELECT animal_id FROM animal_identifier WHERE scheme='levensnummer' AND value=%s", (lev,)).fetchone()["animal_id"]
