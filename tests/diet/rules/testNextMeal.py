"""The next meal and the cooking reminder (Ambrosia plan AM16, 4o)."""

import datetime as dt
from zoneinfo import ZoneInfo

from ambrosia.rules import nextMeal as rules
from ambrosia.rules.nextMeal import NextMeal, clockText, cookingReminder, gapText, nextMealText, showsOn
from ambrosia.rules.reminder import Reminder

helsinki = ZoneInfo("Europe/Helsinki")
anHour = dt.timedelta(hours=1)  # your settings (SE1): an hour ahead, quiet from 22:00 up to 07:00
overnight = (dt.time(22), dt.time(7))


def nextMeal(finishedAt, gapMin, zone, ahead=anHour, quietHours=overnight):
    return rules.nextMeal(finishedAt, gapMin, zone, ahead, quietHours)


def isQuiet(moment, zone, hours=overnight):
    return rules.isQuiet(moment, zone, hours)


def at(day: int, hour: int, minute: int = 0, month: int = 12, year: int = 2026) -> dt.datetime:
    return dt.datetime(year, month, day, hour, minute, tzinfo=helsinki)


def testThePastesExample():
    """Finished at 12:10 with a 3 h gap: the next meal at 15:10, the reminder at 14:10."""
    meal = nextMeal(at(1, 12, 10), 180, helsinki)
    assert meal == NextMeal(at(1, 12, 10), at(1, 15, 10), at(1, 14, 10), quiet=False)
    assert cookingReminder(meal, helsinki) == Reminder(at(1, 14, 10), "Your next meal is at 15:10.")
    assert nextMealText(meal, helsinki) == "Next meal 15:10, cooking reminder 14:10"


def testWithoutAFinishOrAGapThereIsNone():
    assert nextMeal(None, 180, helsinki) is None
    assert nextMeal(at(1, 12, 10), None, helsinki) is None
    assert cookingReminder(None, helsinki) is None


def testOvernightThereIsNoReminder():
    """From 22:00 up to 07:00 (your choice): the next meal still counts, only the reminder is left out."""
    late = nextMeal(at(1, 22, 30), 180, helsinki)  # next meal 01:30, the reminder would be 00:30
    assert late.at == at(2, 1, 30) and late.reminderAt is None and late.quiet
    assert cookingReminder(late, helsinki) is None
    assert nextMealText(late, helsinki) == "Next meal 01:30, no cooking reminder at night"
    assert nextMeal(at(1, 20), 180, helsinki).reminderAt is None  # 22:00 itself is quiet
    assert nextMeal(at(1, 19, 59), 180, helsinki).reminderAt == at(1, 21, 59)
    assert nextMeal(at(2, 5), 180, helsinki).reminderAt == at(2, 7)  # 07:00 itself rings
    assert nextMeal(at(2, 4, 59), 180, helsinki).reminderAt is None


def testQuietHoursAreOnTheLocalClock():
    assert isQuiet(at(1, 23), helsinki) and isQuiet(at(1, 6, 59), helsinki)
    assert not isQuiet(at(1, 7), helsinki) and not isQuiet(at(1, 21, 59), helsinki)
    utc = dt.datetime(2026, 12, 1, 20, 30, tzinfo=dt.UTC)  # 22:30 in Helsinki
    assert isQuiet(utc, helsinki) and not isQuiet(utc, dt.UTC)


def testAGapOfAnHourOrLessHasNoReminder():
    """The reminder would go off at or before the finish itself, so the line has the next meal alone (AM16.5), at
    night too, since it isn't the night that leaves it out."""
    assert nextMeal(at(1, 12), 60, helsinki).reminderAt is None
    assert nextMeal(at(1, 12), 30, helsinki).reminderAt is None
    assert nextMeal(at(1, 12), 61, helsinki).reminderAt == at(1, 12, 1)
    assert not nextMeal(at(1, 12), 60, helsinki).quiet
    assert nextMealText(nextMeal(at(1, 12, 10), 30, helsinki), helsinki) == "Next meal 12:40"
    late = nextMeal(at(1, 23), 45, helsinki)
    assert not late.quiet and nextMealText(late, helsinki) == "Next meal 23:45"


def testTheReminderStaysTheSameOnceItsTimeHasPassed():
    """The next meal's reminder doesn't change as time passes, so the phone only sets it again when the next meal
    changes, and one that went off isn't taken away by a refresh."""
    meal = nextMeal(at(1, 12, 10), 180, helsinki)
    assert cookingReminder(meal, helsinki) == cookingReminder(nextMeal(at(1, 12, 10), 180, helsinki), helsinki)
    assert cookingReminder(meal, helsinki).at == at(1, 14, 10)


def testAcrossSummerTimeTheGapIsRealTime():
    """29 Mar 2026: clocks go from 03:00 to 04:00 in Helsinki. A 3 h gap from 01:30 is 05:30 on the clock."""
    finished = dt.datetime(2026, 3, 29, 1, 30, tzinfo=helsinki)
    meal = nextMeal(finished, 180, helsinki)
    assert clockText(meal.at, helsinki) == "05:30"


def testTheNextMealShowsWhileAheadOrFinishedToday():
    lunch = nextMeal(at(1, 12, 10), 180, helsinki)
    assert showsOn(lunch, at(1, 13), helsinki) and showsOn(lunch, at(1, 23, 59), helsinki)
    assert not showsOn(lunch, at(2, 0, 1), helsinki)
    snack = nextMeal(at(1, 22, 30), 180, helsinki)  # 01:30
    assert showsOn(snack, at(2, 1, 29), helsinki)
    assert not showsOn(snack, at(2, 8), helsinki)
    assert not showsOn(None, at(1, 12), helsinki)


def testTheClockIsReadInTheZoneGiven():
    assert clockText(dt.datetime(2026, 12, 1, 13, 10, tzinfo=dt.UTC), helsinki) == "15:10"


def testTheGapInWords():
    assert [gapText(minutes) for minutes in (180, 210, 45, 60, 720)] == ["3 h", "3 h 30 min", "45 min", "1 h", "12 h"]


def testTheCookingReminderSwitchedOffStillSaysTheNextMeal():
    """cookingReminderAheadMin null (SE1): no reminder and no quiet note, the next meal still shows."""
    meal = nextMeal(at(1, 12, 10), 180, helsinki, ahead=None)
    assert meal == NextMeal(at(1, 12, 10), at(1, 15, 10), None, quiet=False)
    assert cookingReminder(meal, helsinki) is None
    assert nextMealText(meal, helsinki) == "Next meal 15:10"
    assert nextMealText(nextMeal(at(1, 22, 30), 180, helsinki, ahead=None), helsinki) == "Next meal 01:30"


def testAnotherLeadTimeAndQuietHours():
    """A fork's settings: half an hour ahead, quiet from 23:00 up to 06:00, or no quiet hours at all."""
    halfHour = dt.timedelta(minutes=30)
    assert nextMeal(at(1, 12, 10), 180, helsinki, ahead=halfHour).reminderAt == at(1, 14, 40)
    shorter = (dt.time(23), dt.time(6))
    assert nextMeal(at(1, 20), 180, helsinki, quietHours=shorter).reminderAt == at(1, 22)
    assert nextMeal(at(1, 21), 180, helsinki, quietHours=shorter).reminderAt is None  # 23:00 itself is quiet
    assert nextMeal(at(1, 22, 30), 180, helsinki, quietHours=None).reminderAt == at(2, 0, 30)
    assert nextMeal(at(1, 12), 30, helsinki, ahead=dt.timedelta(minutes=20)).reminderAt == at(1, 12, 10)


def testQuietHoursWithinOneDay():
    """Quiet hours that don't wrap past midnight count from the first time up to the second."""
    lunch = (dt.time(13), dt.time(15))
    assert isQuiet(at(1, 13), helsinki, lunch) and isQuiet(at(1, 14, 59), helsinki, lunch)
    assert not isQuiet(at(1, 15), helsinki, lunch) and not isQuiet(at(1, 12, 59), helsinki, lunch)
    assert not isQuiet(at(1, 3), helsinki, None)
