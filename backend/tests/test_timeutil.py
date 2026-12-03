"""Tijd: UTC + oorspronkelijke offset, bedrijfsdag Europe/Amsterdam incl. zomer-/wintertijd. (Zonder database.)"""
from datetime import date, datetime, timezone

import pytest

from boerderijbrein import timeutil
from boerderijbrein.timeutil import AmbiguousLocalTime


def test_offset_preserved_and_utc_stored():
    utc, off = timeutil.parse_timestamp("2026-07-01T05:00:00+02:00")
    assert utc == datetime(2026, 7, 1, 3, 0, tzinfo=timezone.utc) and off == "+02:00"


def test_business_day_around_dst_end():
    # 25-10-2026 01:30 CEST = 24-10 23:30 UTC hoort bij bedrijfsdag 25-10
    assert timeutil.business_date(datetime(2026, 10, 24, 23, 30, tzinfo=timezone.utc)) == date(2026, 10, 25)
    # De bedrijfsdag 25-10-2026 duurt 25 uur
    assert (timeutil.day_end_utc(date(2026, 10, 25)) - timeutil.day_start_utc(date(2026, 10, 25))).total_seconds() == 25 * 3600
    assert (timeutil.day_end_utc(date(2026, 3, 29)) - timeutil.day_start_utc(date(2026, 3, 29))).total_seconds() == 23 * 3600


def test_ambiguous_and_nonexistent_local_times_refused():
    with pytest.raises(AmbiguousLocalTime):
        timeutil.parse_timestamp("2026-10-25 02:30")   # komt twee keer voor
    with pytest.raises(AmbiguousLocalTime):
        timeutil.parse_timestamp("2026-03-29 02:30")   # bestaat niet
    utc, off = timeutil.parse_timestamp("2026-10-25 05:00")
    assert off == "+01:00"
