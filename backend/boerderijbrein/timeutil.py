"""Tijdregels: UTC opslaan, oorspronkelijke offset bewaren, bedrijfsdag in Europe/Amsterdam."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from . import config

FARM_TZ = ZoneInfo("Europe/Amsterdam")


class AmbiguousLocalTime(ValueError):
    pass


def now() -> datetime:
    s = config.settings
    return s.demo_now.astimezone(timezone.utc) if s.demo_now else datetime.now(timezone.utc)


def parse_timestamp(text: str, assume_tz: ZoneInfo | None = FARM_TZ) -> tuple[datetime, str]:
    """Parse een brontijdstip. Retourneert (UTC-tijd, oorspronkelijke offset als tekst).

    Zonder offset wordt de opgegeven tijdzone gebruikt; een dubbelzinnig of niet-bestaand
    lokaal tijdstip (zomer-/wintertijdovergang) wordt geweigerd in plaats van geraden.
    """
    text = text.strip().replace(" ", "T", 1) if "T" not in text else text.strip()
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        if assume_tz is None:
            raise ValueError("tijdstip zonder offset en geen tijdzone in profiel")
        a = dt.replace(tzinfo=assume_tz, fold=0)
        b = dt.replace(tzinfo=assume_tz, fold=1)
        if a.utcoffset() != b.utcoffset():
            raise AmbiguousLocalTime(f"lokaal tijdstip {text} is dubbelzinnig of bestaat niet (tijdsovergang)")
        # niet-bestaande tijd: heen en terug levert iets anders op
        if a.astimezone(timezone.utc).astimezone(assume_tz).replace(tzinfo=None) != dt:
            raise AmbiguousLocalTime(f"lokaal tijdstip {text} bestaat niet (zomertijd)")
        dt = a
    off = dt.utcoffset()
    total = int(off.total_seconds() // 60)
    sign = "+" if total >= 0 else "-"
    offset_text = f"{sign}{abs(total)//60:02d}:{abs(total)%60:02d}"
    return dt.astimezone(timezone.utc), offset_text


def business_date(ts: datetime) -> date:
    return ts.astimezone(FARM_TZ).date()


def day_start_utc(d: date) -> datetime:
    return datetime.combine(d, time(0), tzinfo=FARM_TZ).astimezone(timezone.utc)


def day_end_utc(d: date) -> datetime:
    return day_start_utc(d + timedelta(days=1))


def reference_time(d: date) -> datetime:
    """Peilmoment voor 'groep ten tijde van analysedatum': 12:00 lokale tijd."""
    return datetime.combine(d, time(12), tzinfo=FARM_TZ).astimezone(timezone.utc)
