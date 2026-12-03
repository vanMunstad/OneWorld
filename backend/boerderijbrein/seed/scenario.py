"""Vaste parameters van het SYNTHETISCHE demonstratiescenario.

Alle dieren, aantallen en gebeurtenissen zijn verzonnen. De verwachte uitkomsten hieronder
worden in tests vergeleken met wat de applicatie zelf berekent; ze worden nergens in de
applicatiecode als antwoord gebruikt.
"""
from datetime import date, timedelta

SEED = 20261203
DAY0 = date(2026, 9, 1)
N_DAYS = 90                      # 2026-09-01 t/m 2026-11-29 volledig
PARTIAL_DAY = DAY0 + timedelta(days=90)   # 2026-11-30: alleen ochtendmelking geëxporteerd


def d(i: int) -> date:
    return DAY0 + timedelta(days=i)


def lev(k: int) -> str:
    return f"DEMO-NL-{k:05d}"     # duidelijk synthetisch, geen officieel formaat


N_PRESENT = 120
DEPARTED = 121                   # dier A: had stalnummer 381 tot dag 20
REUSED_STALL = "381"
STALL_REUSER = 81                # dier B: stalnummer 421, vanaf dag 25 nummer 381
GROUP_MOVER = 40                 # Zuid -> Noord op dag 70

NOORD = list(range(1, 41))
MIDDEN = list(range(41, 81))
ZUID = list(range(81, 121))

RATION_CHANGE_DAY = 80           # Noord krijgt rantsoenversie 2
NOORD_DEVIATORS = list(range(3, 37, 3))   # 12 dieren, -25% melk vanaf dag 82
MIDDEN_DEVIATOR = 50             # -20% melk vanaf dag 84 (alleen melk)
INDIVIDUAL = 81                  # -22% melk en -30% herkauwen vanaf dag 86

FRESH = [41, 42, 43, 44, 82, 83, 84, 85]    # droog vanaf dag 25, afgekalfd dag 82-85
LITER_ONLY = [45, 46, 86, 87]                 # melkunit C meldt alleen liters
ARTIFACT_DAY = 86                # avondmelking melkunit B (Midden) ontbreekt in hoofdexport
LATE_CORRECTION_ANIMAL = 60      # afkalfdatum later gecorrigeerd
CONFLICT_ANIMAL = 70             # sensorsysteem en managementpakket verschillen
CORRECTED_MILKING = ("M-00010-089-a", "14.9")  # waarde later gecorrigeerd

EXPECTED = {
    "analysis_date": "2026-11-29",
    "noord_deviating": 12, "noord_comparable": 40,
    "outside_deviating": 2, "outside_comparable": 68,
    "excluded": 12,
}
