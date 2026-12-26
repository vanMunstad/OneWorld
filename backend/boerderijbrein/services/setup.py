"""Inrichting van bedrijven, bronnen en (demo)gebruikers."""
from __future__ import annotations

SOURCES = [
    ("MGMT", "Managementpakket — gesimuleerde export", "generic_tabular", "gesimuleerd", 48),
    ("MELK", "Melksysteem — gesimuleerde export", "generic_tabular", "gesimuleerd", 24),
    ("SENS", "Herkauwsensoren — gesimuleerde export (dagsamenvattingen)", "generic_tabular", "gesimuleerd", 48),
    ("VOER", "Voerregistratie — gesimuleerde export", "generic_tabular", "gesimuleerd", 24 * 7),
    ("ENERGIE", "Energiemeters stal — gesimuleerde export (zon, melkkoeling, overig)", "generic_tabular", "gesimuleerd", 48),
    ("LOKAAL", "Invoer in deze app (notities, taken, uitkomsten)", "local_input", "gesimuleerd", None),
]

DEMO_USERS = [
    ("Eigenaar (demo)", "eigenaar", "demo-eigenaar"),
    ("Medewerker (demo)", "medewerker", "demo-medewerker"),
    ("Bedrijfsverzorger (demo)", "medewerker", "demo-verzorger"),
    ("Dierenarts (demo, alleen lezen)", "adviseur", "demo-adviseur"),
]


def ensure_farm(conn, code: str, name: str, users=DEMO_USERS, token_prefix: str = "") -> int:
    r = conn.execute("SELECT id FROM farm WHERE code=%s", (code,)).fetchone()
    if r is None:
        r = conn.execute("INSERT INTO farm (code, name) VALUES (%s,%s) RETURNING id", (code, name)).fetchone()
    fid = r["id"]
    for scode, sname, adapter, status, fresh in SOURCES:
        conn.execute("""INSERT INTO source (farm_id, code, name, adapter_id, support_status, expected_freshness_hours)
                        VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT (farm_id, code) DO NOTHING""", (fid, scode, sname, adapter, status, fresh))
    for uname, role, token in users:
        conn.execute("INSERT INTO app_user (farm_id, name, role, token) VALUES (%s,%s,%s,%s) ON CONFLICT (token) DO NOTHING",
                     (fid, uname, role, token_prefix + token))
    return fid


def source_id(conn, farm_id: int, code: str) -> int:
    return conn.execute("SELECT id FROM source WHERE farm_id=%s AND code=%s", (farm_id, code)).fetchone()["id"]
