"""Synthetische energie-uurwaarden: zon op het staldak, melkkoeling, overig verbruik en tanktemperatuur.

Alles is verzonnen (geen weerdata, geen echte installatie). Eigen toevalsgenerator, zodat de andere
demobestanden byte-gelijk blijven. De koeling volgt twee melkbeurten (rond 05:00 en 17:00).
"""
from __future__ import annotations

import math
import random
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from . import scenario as S

TZ = ZoneInfo("Europe/Amsterdam")
PV_KWP = 60                      # demo-installatie
MILK_KG_PER_DAY = 3600           # demo: ± 120 koeien
DIRECT_KWH_PER_1000KG = 14.0     # uitgangspunt directe koeling zonder voorkoeler, zie docs/energie.md
OTHER_KWH_PER_DAY = 125.0
MISSING_DAY, MISSING_HOURS = 43, range(9, 14)   # 14-10: vijf uren ontbreken in de export
COOL_SHAPE = {5: .16, 6: .19, 7: .12, 8: .03, 17: .16, 18: .19, 19: .12, 20: .03}
HEADER = ["meting_id", "uur_start", "zon_kwh", "koeling_kwh", "overig_kwh", "tanktemp_c"]


def _solar_shape(utc_mid: datetime) -> float:
    """Sinus van de zonnehoogte op 52,2° N, 5,5° O (benadering); 0 als de zon onder is."""
    doy = utc_mid.timetuple().tm_yday
    decl = math.radians(-23.44) * math.cos(2 * math.pi * (doy + 10) / 365)
    lat = math.radians(52.2)
    hour_angle = math.radians(15 * (utc_mid.hour + utc_mid.minute / 60 + 5.5 / 15 - 12))
    return max(0.0, math.sin(lat) * math.sin(decl) + math.cos(lat) * math.cos(decl) * math.cos(hour_angle))


def rows() -> list[list[str]]:
    rnd = random.Random(S.SEED + 10)
    out = []
    nl = lambda v, n=2: f"{v:.{n}f}".replace(".", ",")  # noqa: E731
    for i in range(S.N_DAYS + 1):
        day = S.d(i)
        clear = rnd.choice([0.15, 0.3, 0.5, 0.7, 0.9, 0.95])
        milk = MILK_KG_PER_DAY * (1 + rnd.gauss(0, 0.015))
        t = datetime.combine(day, time(0), tzinfo=TZ).astimezone(UTC)
        end = datetime.combine(day + timedelta(days=1), time(0), tzinfo=TZ).astimezone(UTC)
        while t < end:
            local = t.astimezone(TZ)
            solar = PV_KWP * 0.95 * _solar_shape(t + timedelta(minutes=30)) * clear * (1 + rnd.uniform(-.12, .12))
            share = COOL_SHAPE.get(local.hour, 0)
            cool = milk / 1000 * DIRECT_KWH_PER_1000KG * share
            other = OTHER_KWH_PER_DAY / 24 * (1.6 if local.hour in (5, 6, 17, 18) else 0.88) * (1 + rnd.uniform(-.1, .1))
            temp = 3.6 + 8 * share + rnd.uniform(-.1, .1)
            skip = (i == MISSING_DAY and local.hour in MISSING_HOURS) or (i == S.N_DAYS and local.hour >= 8)
            if not skip:
                out.append([f"E-{t:%Y%m%d%H}", local.isoformat(), nl(solar), nl(cool), nl(other), nl(temp, 1)])
            t += timedelta(hours=1)
    out.append(["E-X-1", "2026-10-02T12:00:00+02:00", "-4,00", "0,00", "4,00", "3,6"])   # negatieve opbrengst
    out.append(["E-X-2", "2026-10-03T12:00:00+02:00", "storing", "0,00", "4,00", "3,6"])  # geen getal
    return out
