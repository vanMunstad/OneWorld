"""Zonnestroom en melkkoeling: vergelijkt de gemeten situatie met een berekende ijsbuffer.

ALLEEN ADVIES: deze module schakelt niets en kent geen verbinding met een koelmachine.

Model `zonkoeling-v1-demo` (uurwaarden):
- De melk gaat altijd voor. Wat de buffer niet dekt, koelt de bestaande koeling direct, in hetzelfde uur.
- De buffer laadt uitsluitend met zonnestroom die na al het andere verbruik over is.
- IJs maken kost meer stroom dan direct koelen (ICE_FACTOR). Die extra stroom telt volledig mee.
- Capaciteit en laadvermogen zijn uitgedrukt in elektrische kWh aan de laadkant.
- Een buffer begint leeg en houdt zijn inhoud over de dagen heen; stilstandsverlies telt per uur.
- Na een onvolledige dag begint de buffer weer leeg: ontbrekende uren zijn onbekend, niet nul.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta

from .. import timeutil

CALC_ID = "zonkoeling-v1-demo"
BUFFERS = [20, 40, 60]           # kWh, keuze in de demo
CHARGE_KW = 10.0                 # maximaal laadvermogen
DIRECT_KWH_PER_1000KG = 14.0
ICE_KWH_PER_1000KG = 20.0
ICE_FACTOR = ICE_KWH_PER_1000KG / DIRECT_KWH_PER_1000KG
LOSS_PER_HOUR = 0.004
KEYS = ("solar", "cooling", "other", "direct_now", "import_now", "export_now",
        "charge", "from_buffer", "direct_new", "import_new", "export_new")


def _expected_hours(day: date) -> int:
    return round((timeutil.day_end_utc(day) - timeutil.day_start_utc(day)).total_seconds() / 3600)


def simulate(hours: list[dict], buffer_kwh: float, start: float = 0.0) -> tuple[list[dict], float]:
    """Rekent opeenvolgende uren door. Invoer: solar, cooling (directe koeling) en other in kWh."""
    level, out = start, []
    for h in hours:
        solar, cooling, other = h["solar"], h["cooling"], h["other"]
        level *= 1 - LOSS_PER_HOUR
        need_ice = cooling * ICE_FACTOR                    # laadstroom die dit uur koeling vertegenwoordigt
        used = min(level, need_ice)
        from_buffer = used / ICE_FACTOR                    # vermeden directe koelstroom
        direct = cooling - from_buffer
        level -= used
        surplus = max(0.0, solar - other - direct)
        charge = min(surplus, CHARGE_KW, buffer_kwh - level)
        level += charge
        load_now, load_new = other + cooling, other + direct + charge
        out.append({**h, "direct_now": min(max(0.0, solar - other), cooling),
                    "import_now": max(0.0, load_now - solar), "export_now": max(0.0, solar - load_now),
                    "charge": charge, "from_buffer": from_buffer, "direct_new": direct,
                    "import_new": max(0.0, load_new - solar), "export_new": max(0.0, solar - load_new),
                    "buffer": level})
    return out, level


def _load(conn, farm_id: int) -> dict[date, list[dict]]:
    days: dict[date, list[dict]] = defaultdict(list)
    for r in conn.execute("""SELECT hour_start, business_date, solar_kwh, cooling_kwh, other_kwh, tank_temp_c, delivery_id
                             FROM energy_hour WHERE farm_id=%s AND superseded_at IS NULL ORDER BY hour_start""", (farm_id,)):
        days[r["business_date"]].append({
            "hour": r["hour_start"], "solar": float(r["solar_kwh"]), "cooling": float(r["cooling_kwh"]),
            "other": float(r["other_kwh"]), "temp": None if r["tank_temp_c"] is None else float(r["tank_temp_c"]),
            "delivery_id": r["delivery_id"]})
    return days


def _run(conn, farm_id: int, buffer_kwh: float) -> dict[date, dict]:
    days = _load(conn, farm_id)
    result, level, previous = {}, 0.0, None
    for day in sorted(days):
        hours = days[day]
        expected = _expected_hours(day)
        if len(hours) != expected:
            result[day] = {"complete": False, "hours": hours, "n": len(hours), "expected": expected}
            level, previous = 0.0, None
            continue
        if previous != day - timedelta(days=1):
            level = 0.0
        sim, level = simulate(hours, buffer_kwh, level)
        result[day] = {"complete": True, "hours": sim, "n": len(hours), "expected": expected,
                       "totals": {k: sum(h[k] for h in sim) for k in KEYS}}
        previous = day
    return result


def _summary(totals: list[dict]) -> dict:
    t = {k: round(sum(x[k] for x in totals), 1) for k in KEYS}
    t["days"] = len(totals)
    t["import_saved"] = round(t["import_now"] - t["import_new"], 1)
    t["export_less"] = round(t["export_now"] - t["export_new"], 1)
    t["cooling_from_solar_pct"] = round(100 * t["direct_now"] / t["cooling"]) if t["cooling"] else None
    t["cooling_from_buffer_pct"] = round(100 * t["from_buffer"] / t["cooling"]) if t["cooling"] else None
    return t


def assumptions(buffer_kwh: int) -> dict:
    return {"calc_id": CALC_ID, "buffer_kwh": buffer_kwh, "charge_kw": CHARGE_KW,
            "direct_kwh_per_1000kg": DIRECT_KWH_PER_1000KG, "ice_kwh_per_1000kg": ICE_KWH_PER_1000KG,
            "loss_pct_per_hour": LOSS_PER_HOUR * 100, "demo_import_price": 0.25, "demo_export_price": 0.05}


def overview(conn, farm_id: int, buffer_kwh: int) -> dict | None:
    run = _run(conn, farm_id, buffer_kwh)
    if not run:
        return None
    good = [(d, r) for d, r in run.items() if r["complete"]]
    months = defaultdict(list)
    for d, r in good:
        months[d.strftime("%Y-%m")].append(r["totals"])
    temps = [h["temp"] for r in run.values() for h in r["hours"] if h["temp"] is not None]
    src = conn.execute("""SELECT DISTINCT d.id, d.filename, s.name FROM energy_hour e JOIN raw_delivery d ON d.id=e.delivery_id
                          JOIN source s ON s.id=e.source_id WHERE e.farm_id=%s AND e.superseded_at IS NULL ORDER BY d.id""", (farm_id,)).fetchall()
    by_gain = sorted(good, key=lambda x: x[1]["totals"]["import_now"] - x[1]["totals"]["import_new"])
    return {"buffers": BUFFERS, "assumptions": assumptions(buffer_kwh), "total": _summary([r["totals"] for _, r in good]),
            "months": [{"month": m, **_summary(t)} for m, t in sorted(months.items())],
            "days": [{"date": d.isoformat(), "complete": r["complete"], "n": r["n"], "expected": r["expected"],
                      "solar": round(r["totals"]["solar"], 1) if r["complete"] else None} for d, r in sorted(run.items())],
            "best_day": by_gain[-1][0].isoformat() if good else None,
            "worst_day": by_gain[0][0].isoformat() if good else None,
            "tank_temp_max": max(temps) if temps else None, "deliveries": src}


def day_detail(conn, farm_id: int, day: date, buffer_kwh: int) -> dict | None:
    r = _run(conn, farm_id, buffer_kwh).get(day)
    if r is None:
        return None

    def view(h: dict) -> dict:
        ts: datetime = h["hour"]
        o = {k: round(v, 2) for k, v in h.items() if k in KEYS or k == "buffer"}
        return {**o, "hour": ts.astimezone(timeutil.FARM_TZ).isoformat(), "temp": h["temp"]}
    out = {"date": day.isoformat(), "complete": r["complete"], "n": r["n"], "expected": r["expected"],
           "assumptions": assumptions(buffer_kwh), "hours": [view(h) for h in r["hours"]]}
    if r["complete"]:
        out["totals"] = _summary([r["totals"]])
    else:
        out["reason"] = (f"Van deze dag zijn {r['n']} van {r['expected']} uren geleverd. De rest is onbekend, niet nul. "
                         "Daarom is er voor deze dag geen vergelijking berekend.")
    return out
