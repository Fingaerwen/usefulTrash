"""Steps and calories from Health Connect (gym/rules/health.py, plan HC1.1 to HC1.4)."""

import datetime as dt

from gym.rules.health import HealthDay, StoredDay, changedDays, kcalText, readHealthDays, readWindow

today = dt.date(2026, 11, 28)


def testTheFirstReadGoes30DaysBackThen7():
    assert readWindow([], today) == (today - dt.timedelta(days=29), today)
    assert readWindow([today - dt.timedelta(days=3)], today) == (today - dt.timedelta(days=6), today)


def testReadingsBecomeDaysWithWholeKcal():
    raw = [{"date": "2026-11-27", "steps": 9500, "totalKcal": 2310.5},
           {"date": "2026-11-26", "steps": None, "totalKcal": 1350.2},  # calories, no steps
           {"date": "2026-11-25", "steps": None, "totalKcal": None},  # nothing: left out
           {"date": "2026-11-29", "steps": 10, "totalKcal": None},  # after today: left out
           {"date": "2026-11-24", "steps": 900000, "totalKcal": None},  # no phone counts that
           {"date": "2026-11-23", "steps": 100, "totalKcal": 30001},  # nor that
           {"date": "soon"}, "x"]
    days, skipped = readHealthDays(raw, today)
    assert days == [HealthDay(dt.date(2026, 11, 27), 9500, 2311), HealthDay(dt.date(2026, 11, 26), 0, 1350)]
    assert len(skipped) == 4


def testOnlyChangedOrTypedDaysAreWritten():
    """HC1.2, HC1.3: a late OHealth sync changes a day, and Health Connect replaces typed steps."""
    same = HealthDay(dt.date(2026, 11, 26), 8000, 2200)
    later = HealthDay(dt.date(2026, 11, 27), 9500, 2310)
    typed = HealthDay(dt.date(2026, 11, 28), 4000, 1200)
    stored = {same.date: StoredDay(8000, 2200, True), later.date: StoredDay(7000, 2100, True),
              typed.date: StoredDay(4000, None, False)}
    assert changedDays([same, later, typed], stored) == [later, typed]


def testKcalText():
    assert kcalText(2310) == "Total 2,310 kcal" and kcalText(None) == ""
