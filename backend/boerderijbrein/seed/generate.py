"""Genereer de synthetische demonstratiebestanden (vaste seed).

Gebruik: python -m boerderijbrein.seed.generate [doelmap]
"""
from __future__ import annotations

import csv
import random
import sys
from datetime import datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from openpyxl import Workbook

from . import energy
from . import scenario as S

TZ = ZoneInfo("Europe/Amsterdam")
HEADER_NOTE = "SYNTHETISCH"


def _ts(day, hh, mm=0) -> str:
    return datetime.combine(day, time(hh, mm), tzinfo=TZ).isoformat()


def _write_csv(path: Path, header: list[str], rows: list[list]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(header)
        w.writerows(rows)


def _save_deterministic(wb, path: Path) -> None:
    """Excel-bestand met vaste metadata en zip-tijden, zodat dezelfde seed dezelfde bytes (hash) geeft."""
    import io
    import zipfile
    fixed = datetime(2026, 12, 1, 0, 0)
    wb.properties.created = fixed
    wb.properties.modified = fixed
    wb.properties.creator = "boerderijbrein-seed"
    buf = io.BytesIO()
    wb.save(buf)
    src = zipfile.ZipFile(io.BytesIO(buf.getvalue()))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in sorted(src.infolist(), key=lambda i: i.filename):
            data = src.read(info.filename)
            if info.filename == "docProps/core.xml":
                import re
                data = re.sub(rb"<dcterms:modified[^>]*>[^<]*</dcterms:modified>",
                              b'<dcterms:modified xsi:type="dcterms:W3CDTF">2026-12-01T00:00:00Z</dcterms:modified>', data)
            zi = zipfile.ZipInfo(info.filename, date_time=(2026, 12, 1, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            dst.writestr(zi, data)


def stall_periods(k: int):
    if k == S.DEPARTED:
        return [(S.REUSED_STALL, "2024-05-01", S.d(20).isoformat())]
    if k == S.STALL_REUSER:
        return [("421", "2023-01-01", S.d(25).isoformat()), (S.REUSED_STALL, S.d(25).isoformat(), "")]
    return [(str(300 + k), "2023-01-01", "")]


def generate(out: Path) -> dict[str, Path]:
    rnd = random.Random(S.SEED)
    out.mkdir(parents=True, exist_ok=True)
    files: dict[str, Path] = {}
    animals = list(range(1, S.N_PRESENT + 1)) + [S.DEPARTED]
    base_yield = {k: round(rnd.uniform(24, 38), 1) for k in animals}
    base_rum = {k: rnd.randint(470, 560) for k in animals}
    calving = {}
    for k in animals:
        calving[k] = S.d(0) - timedelta(days=rnd.randint(30, 200))
    fresh_calving = {k: S.d(82 + i % 4) for i, k in enumerate(S.FRESH)}
    calving.update(fresh_calving)
    calving[S.LATE_CORRECTION_ANIMAL] = S.d(39)   # 10-10; eerst als 10-12 geregistreerd
    calving[S.CONFLICT_ANIMAL] = S.d(31)          # 10-02 volgens managementpakket

    # 01 stallijst
    rows = []
    for k in animals:
        for nr, vanaf, tot in stall_periods(k):
            rows.append([S.lev(k), nr, vanaf, tot, f"Demo {k}", (S.d(0) - timedelta(days=900 + k * 3)).isoformat(),
                         S.d(20).isoformat() if k == S.DEPARTED else ""])
    files["01"] = out / "01_stallijst.csv"
    _write_csv(files["01"], ["levensnummer", "diernr", "diernr_vanaf", "diernr_tot", "naam", "geboortedatum", "afvoerdatum"], rows)

    # 02 groepen (voergroepen), met wisselaar
    rows = []
    def grp(k):
        return "NOORD" if k in S.NOORD else "MIDDEN" if k in S.MIDDEN else "ZUID"
    for k in animals:
        if k == S.GROUP_MOVER:
            rows.append([f"L-{k:05d}-1", S.lev(k), "ZUID", "2026-08-01T08:00:00+02:00", _ts(S.d(70), 8), "2026-08-01T08:00:00+02:00"])
            rows.append([f"L-{k:05d}-2", S.lev(k), "NOORD", _ts(S.d(70), 8), "", _ts(S.d(70), 8)])
        elif k == S.DEPARTED:
            rows.append([f"L-{k:05d}-1", S.lev(k), "ZUID", "2026-08-01T08:00:00+02:00", _ts(S.d(20), 10), "2026-08-01T08:00:00+02:00"])
        else:
            rows.append([f"L-{k:05d}-1", S.lev(k), grp(k), "2026-08-01T08:00:00+02:00", "", "2026-08-01T08:00:00+02:00"])
    files["02"] = out / "02_groepen.csv"
    _write_csv(files["02"], ["lidmaatschap_id", "levensnummer", "groep", "vanaf", "tot", "geregistreerd_op"], rows)

    # 03 rantsoenen (aangeboden aan groep; geen individuele opname)
    rc = S.d(S.RATION_CHANGE_DAY)
    rows = [
        ["R-1", "NOORD", "RANTSOEN-N", "1", "Basisrantsoen Noord (demo)", "2026-08-01T06:00:00+02:00", _ts(rc, 10), "2026-08-01T06:00:00+02:00"],
        ["R-2", "NOORD", "RANTSOEN-N", "2", "Nieuwe voerpartij snijmaïs (demo)", _ts(rc, 10), "", _ts(rc, 10)],
        ["R-3", "MIDDEN", "RANTSOEN-M", "1", "Basisrantsoen Midden (demo)", "2026-08-01T06:00:00+02:00", "", "2026-08-01T06:00:00+02:00"],
        ["R-4", "ZUID", "RANTSOEN-Z", "1", "Basisrantsoen Zuid (demo)", "2026-08-01T06:00:00+02:00", _ts(S.d(50), 10), "2026-08-01T06:00:00+02:00"],
        ["R-5", "ZUID", "RANTSOEN-Z", "2", "Andere krachtvoerverdeling (demo)", _ts(S.d(50), 10), "", _ts(S.d(50), 10)],
    ]
    files["03"] = out / "03_rantsoenen.csv"
    _write_csv(files["03"], ["registratie_id", "groep", "rantsoen", "versie", "omschrijving", "aangeboden_vanaf", "aangeboden_tot", "geregistreerd_op"], rows)

    # 04 gebeurtenissen managementpakket (afkalven); late correctie volgt in 08
    rows = []
    for k in animals:
        c = calving[k]
        known = c
        if k == S.LATE_CORRECTION_ANIMAL:
            rows.append([f"G-{k:05d}-K", S.lev(k), "afkalven", S.d(41).isoformat(), _ts(S.d(41), 18)])
            continue
        rows.append([f"G-{k:05d}-K", S.lev(k), "afkalven", c.isoformat(), _ts(known, 18)])
    files["04"] = out / "04_gebeurtenissen.csv"
    _write_csv(files["04"], ["gebeurtenis_id", "levensnummer", "soort", "datum", "geregistreerd_op"], rows)

    # 05 melkingen (melksysteem). 2 melkingen/dag: 05:00 en 17:00.
    rows = []
    unit_of = {}
    for k in animals:
        unit_of[k] = "C" if k in S.LITER_ONLY else ("B" if k in S.MIDDEN else "A")
    supplement = []
    for i in range(S.N_DAYS + 1):
        day = S.d(i)
        for k in animals:
            if k == S.DEPARTED and i >= 20:
                continue
            if k in S.FRESH and 25 <= i < (fresh_calving[k] - S.DAY0).days:
                continue  # droogstaand: geen melkingen
            daily = base_yield[k] - 0.02 * i
            if k in S.FRESH and i >= (fresh_calving[k] - S.DAY0).days:
                daily = base_yield[k] * 0.8
            factor = 1.0
            if k in S.NOORD_DEVIATORS and i >= 82:
                factor = 0.75
            if k == S.MIDDEN_DEVIATOR and i >= 84:
                factor = 0.80
            if k == S.INDIVIDUAL and i >= 86:
                factor = 0.78
            stall = S.REUSED_STALL if k == S.DEPARTED else ("421" if (k == S.STALL_REUSER and i < 25) else str(300 + k))
            for slot, hh in (("o", 5), ("a", 17)):
                if i == S.N_DAYS and slot == "a":
                    continue  # export stopt op 30-11 na de ochtendmelking
                kg = daily * factor * 0.5 * (1 + rnd.gauss(0, 0.02))
                rid = f"M-{k:05d}-{i:03d}-{slot}"
                unit = "L" if unit_of[k] == "C" else "kg"
                val = kg / 1.03 if unit == "L" else kg
                row = [rid, stall, _ts(day, hh), f"{val:.1f}".replace(".", ","), unit, f"melkunit {unit_of[k]}"]
                if i == S.ARTIFACT_DAY and slot == "a" and unit_of[k] == "B":
                    supplement.append(row)
                    continue
                rows.append(row)
    # Identiteitsproblemen die in quarantaine moeten
    rows.append(["M-X-1", "999", _ts(S.d(10), 5), "15,0", "kg", "melkunit A"])          # onbekend nummer
    rows.append(["M-X-2", S.REUSED_STALL, _ts(S.d(22), 5), "14,0", "kg", "melkunit A"])  # 381 in tussenperiode
    rows.append(["M-X-3", "421", _ts(S.d(30), 5), "13,0", "kg", "melkunit A"])           # verlopen alias
    rows.append(["M-X-4", "305", _ts(S.d(30), 5), "onbekend", "kg", "melkunit A"])       # ongeldige waarde
    rows.append(rows[0][:])                                                              # dubbele regel
    milk_rows = rows
    files["05"] = out / "05_melkingen.csv"
    _write_csv(files["05"], ["melking_id", "diernr", "tijdstip", "melk", "eenheid", "melkplaats"], rows)

    # 06 herkauwen (sensorsysteem, Excel) — tweede onafhankelijke bron
    wb = Workbook()
    ws = wb.active
    ws.title = "herkauwen"
    ws.append(["levensnummer", "datum", "herkauwen_min"])
    for i in range(S.N_DAYS):
        for k in range(1, S.N_PRESENT + 1):
            f = 0.70 if (k == S.INDIVIDUAL and i >= 86) else 1.0
            ws.append([S.lev(k), S.d(i), int(base_rum[k] * f * (1 + rnd.gauss(0, 0.03)))])
    files["06"] = out / "06_herkauwen.xlsx"
    _save_deterministic(wb, files["06"])

    # 07 sensorsysteem: afkalfmomenten (overlap met managementpakket, één conflict)
    rows = []
    for k in S.FRESH + [S.CONFLICT_ANIMAL]:
        c = S.d(34) if k == S.CONFLICT_ANIMAL else calving[k]
        rows.append([f"SG-{k:05d}", S.lev(k), "afkalven", c.isoformat(), _ts(c, 20)])
    files["07"] = out / "07_sensor_gebeurtenissen.csv"
    _write_csv(files["07"], ["gebeurtenis_id", "levensnummer", "soort", "datum", "geregistreerd_op"], rows)

    # 08 late correctie van afkalfdatum (zelfde gebeurtenis-id, andere datum)
    files["08"] = out / "08_correcties.csv"
    _write_csv(files["08"], ["gebeurtenis_id", "levensnummer", "soort", "datum", "geregistreerd_op"],
               [[f"G-{S.LATE_CORRECTION_ANIMAL:05d}-K", S.lev(S.LATE_CORRECTION_ANIMAL), "afkalven",
                 S.d(39).isoformat(), "2026-11-15T09:00:00+01:00"]])

    # 09 aanvulling melksysteem: ontbrekende avondmelkingen + correctie + overlap (duplicaten)
    corr_id, corr_val = S.CORRECTED_MILKING
    extra = [r[:] for r in milk_rows[:50]]                    # al geleverde regels: moeten als dubbel tellen
    for r in milk_rows:
        if r[0] == corr_id:
            fixed = r[:]
            fixed[3] = corr_val
            extra.append(fixed)
    files["09"] = out / "09_melkingen_aanvulling.csv"
    _write_csv(files["09"], ["melking_id", "diernr", "tijdstip", "melk", "eenheid", "melkplaats"], supplement + extra)

    # 10 energie-uurwaarden (zon op het dak, melkkoeling, overig verbruik)
    files["10"] = out / "10_energie.csv"
    _write_csv(files["10"], energy.HEADER, energy.rows())

    (out / "LEESMIJ.txt").write_text(
        "SYNTHETISCHE DEMONSTRATIEGEGEVENS — geen echte dieren, bedrijven of leveranciersexports.\n"
        f"Gegenereerd met seed {S.SEED}. Kolomnamen zijn verzonnen voor de generieke CSV/Excel-import\n"
        "en zijn GEEN veldnamen van een bestaand leverancierssysteem.\n", encoding="utf-8")
    return files


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[3] / "data" / "demo"
    for key, p in generate(target).items():
        print(key, p)
