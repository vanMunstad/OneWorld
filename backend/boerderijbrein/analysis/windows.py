"""Deterministische observatievensters per dier: basisperiode vs. recent venster.

Resultaat gaat naar tabel observation_window (afgeleid, reproduceerbaar, met calc_id).
"""
from __future__ import annotations

import json
from collections import defaultdict
from datetime import date, timedelta

from .. import jobs, timeutil
from .coverage import last_complete_day
from .rules import METRICS, WINDOW_CALC


def _present_animals(conn, farm_id: int, d: date) -> set[int]:
    ref = timeutil.reference_time(d)
    return {r["animal_id"] for r in conn.execute(
        """SELECT DISTINCT m.animal_id FROM membership m JOIN animal_group g ON g.id=m.group_id
           WHERE m.farm_id=%s AND g.purpose='voergroep' AND m.valid_from <= %s AND (m.valid_to IS NULL OR m.valid_to > %s)""",
        (farm_id, ref, ref))}


def compute_windows(conn, farm_id: int, job_id: int | None = None) -> dict:
    calc = WINDOW_CALC
    b_from, b_to = calc["baseline_days"]
    w_from, w_to = calc["window_days"]
    summary = {}
    now = timeutil.now()
    for metric, spec in METRICS.items():
        src = conn.execute("SELECT id FROM source WHERE farm_id=%s AND code=%s", (farm_id, spec["source"])).fetchone()
        last = last_complete_day(conn, farm_id, src["id"], metric) if src else None
        conn.execute("DELETE FROM observation_window WHERE farm_id=%s AND metric=%s AND calc_id=%s",
                     (farm_id, metric, calc["calc_id"]))
        if last is None:
            summary[metric] = {"last_complete_day": None, "windows": 0}
            continue
        dates = [last - timedelta(days=i) for i in range(calc["eval_days"])]
        start = min(dates) - timedelta(days=b_from)
        daily = defaultdict(dict)    # animal -> date -> (total, n, deliveries, devices)
        for r in conn.execute(
                """SELECT animal_id, business_date, sum(value) AS total, count(*) AS n,
                          array_agg(DISTINCT delivery_id) AS deliveries, array_agg(DISTINCT device_id) AS devices
                   FROM observation WHERE farm_id=%s AND metric=%s AND superseded_at IS NULL
                     AND business_date BETWEEN %s AND %s GROUP BY animal_id, business_date""",
                (farm_id, metric, start, last)):
            daily[r["animal_id"]][r["business_date"]] = (float(r["total"]), r["n"], r["deliveries"],
                                                         [x for x in r["devices"] if x is not None])
        # Dieren met alleen niet-vergelijkbare eenheid (liter) in de periode
        other_unit = set()
        if metric == "melk_massa_kg":
            other_unit = {r["animal_id"] for r in conn.execute(
                """SELECT DISTINCT animal_id FROM observation WHERE farm_id=%s AND metric='melk_volume_l'
                   AND superseded_at IS NULL AND business_date BETWEEN %s AND %s""", (farm_id, start, last))}
        n = 0
        for d in dates:
            base_days = [d - timedelta(days=i) for i in range(b_from, b_to - 1, -1)]
            win_days = [d - timedelta(days=i) for i in range(w_from, w_to - 1, -1)]
            for aid in sorted(_present_animals(conn, farm_id, d)):
                series = daily.get(aid, {})
                miss_b = [x for x in base_days if x not in series]
                miss_w = [x for x in win_days if x not in series]
                bm = wm = ratio = None
                deviating = None
                if not series and aid in other_unit:
                    status, reason = "onvergelijkbaar", "alleen melkvolume in liters; geen vastgelegde omrekening naar kg"
                elif miss_b or miss_w:
                    status = "onvoldoende"
                    reason = (f"{len(miss_b)} van {len(base_days)} basisdagen en {len(miss_w)} van {len(win_days)} "
                              "vensterdagen zonder waarnemingen")
                else:
                    status, reason = "voldoende", None
                    bm = sum(series[x][0] for x in base_days) / len(base_days)
                    wm = sum(series[x][0] for x in win_days) / len(win_days)
                    ratio = wm / bm if bm > 0 else None
                    deviating = (ratio is not None and ratio <= spec["threshold"])
                used = [series[x] for x in base_days + win_days if x in series]
                deliveries = sorted({i for u in used for i in u[2]})
                devices = sorted({i for u in used for i in u[3]})
                conn.execute(
                    """INSERT INTO observation_window (farm_id, animal_id, metric, analysis_date, calc_id, baseline_from, baseline_to,
                       window_from, window_to, baseline_mean, window_mean, ratio, coverage_status, coverage_reason, deviating,
                       delivery_ids, device_ids, computed_at, computed_job_id)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (farm_id, aid, metric, d, calc["calc_id"], base_days[0], base_days[-1], win_days[0], win_days[-1],
                     round(bm, 3) if bm is not None else None, round(wm, 3) if wm is not None else None,
                     round(ratio, 4) if ratio is not None else None, status, reason, deviating,
                     deliveries, devices, now, job_id))
                n += 1
        summary[metric] = {"last_complete_day": last.isoformat(), "dates": [x.isoformat() for x in sorted(dates)], "windows": n}
    jobs.enqueue(conn, farm_id, "project_graph", {"analyze": True, "windows_job": job_id})
    return summary


def daily_series(conn, animal_id: int, metric: str, start: date, end: date) -> list[dict]:
    rows = conn.execute("""SELECT business_date, sum(value) AS total, count(*) AS n FROM observation
                           WHERE animal_id=%s AND metric=%s AND superseded_at IS NULL AND business_date BETWEEN %s AND %s
                           GROUP BY business_date ORDER BY business_date""", (animal_id, metric, start, end)).fetchall()
    return [{"date": r["business_date"].isoformat(), "value": round(float(r["total"]), 1), "n": r["n"]} for r in rows]


__all__ = ["compute_windows", "daily_series", "json"]
