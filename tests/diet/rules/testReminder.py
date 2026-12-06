"""The evening reminder of the food left today (Ambrosia plan AM14.3, 4m)."""

import datetime as dt
from zoneinfo import ZoneInfo

from ambrosia.rules.foods import Values
from ambrosia.rules import reminder as rules
from ambrosia.rules.reminder import Reminder, leftOf, leftText
from ambrosia.rules.targets import DayTargets
from ambrosia.rules.today import DayView

helsinki = ZoneInfo("Europe/Helsinki")
left = Values(720.4, 35.4)
full = Values(3200, 160)
eight = dt.time(20)  # your settings' eveningReminderAt (SE1)


def eveningReminder(now, zone, todayLeft, tomorrowLeft, at=eight):
    return rules.eveningReminder(now, zone, todayLeft, tomorrowLeft, at)


def at(day: int, hour: int, minute: int = 0, month: int = 12, year: int = 2026) -> dt.datetime:
    return dt.datetime(year, month, day, hour, minute, tzinfo=helsinki)


def testBeforeEightWithFoodLeftItsTonights():
    assert eveningReminder(at(1, 13), helsinki, left, full) == Reminder(at(1, 20),
                                                                         "720 kcal and 35 g protein left today")


def testOnceTheTargetIsHitOrAfterEightItsTomorrows():
    tomorrow = Reminder(at(2, 20), "3,200 kcal and 160 g protein left today")
    assert eveningReminder(at(1, 13), helsinki, Values(0.4, 20), full) == tomorrow  # under half a kcal is hit
    assert eveningReminder(at(1, 13), helsinki, Values(-150, -10), full) == tomorrow  # over
    assert eveningReminder(at(1, 20), helsinki, left, full) == tomorrow  # 20:00 itself is too late for tonight
    assert eveningReminder(at(1, 23, 59), helsinki, left, full) == tomorrow
    early = Reminder(at(2, 20), "720 kcal and 35 g protein left today")  # just after midnight it's the new day's
    assert eveningReminder(at(2, 0, 5), helsinki, left, full) == early


def testFoodLoggedAheadCountsForTomorrow():
    assert eveningReminder(at(1, 21), helsinki, left, Values(2400, 100)).body == "2,400 kcal and 100 g protein left today"


def testNoTargetsOrNothingLeftMeansNone():
    assert eveningReminder(at(1, 13), helsinki, None, None) is None
    assert eveningReminder(at(1, 21), helsinki, left, None) is None
    assert eveningReminder(at(1, 21), helsinki, None, Values(0, 50)) is None


def testTheProteinOnlyWhileSomeIsLeft():
    assert leftText(Values(720, 0.4)) == "720 kcal left today"
    assert leftText(Values(720, -12)) == "720 kcal left today"
    assert leftText(Values(1234.5, 1)) == "1,234 kcal and 1 g protein left today"  # rounded half to even


def testEightOClockKeepsToSummerTime():
    """Finland's clocks go forward on Sunday 28 Mar 2027: 20:00 is 18:00 UTC the day before and 17:00 UTC then."""
    before = eveningReminder(at(27, 13, month=3, year=2027), helsinki, left, full)
    after = eveningReminder(at(27, 21, month=3, year=2027), helsinki, left, full)
    assert before.at.astimezone(dt.UTC).hour == 18 and after.at.astimezone(dt.UTC).hour == 17
    assert after.at.astimezone(helsinki).hour == 20


def testWhatsLeftOfADay():
    monday = dt.date(2026, 11, 30)
    day = DayView(monday, "training", DayTargets(3200, 160, 90, 440), Values(1600, 101, 45, 199))
    assert leftOf(day) == Values(1600, 59)
    assert leftOf(DayView(monday, "training", None, Values(500, 20))) is None


def testAnotherTimeOrNone():
    """A fork's settings: the reminder at 19:30, or switched off (null) with no reminder at all (SE1)."""
    assert eveningReminder(at(1, 13), helsinki, left, full, dt.time(19, 30)).at == at(1, 19, 30)
    assert eveningReminder(at(1, 19, 45), helsinki, left, full, dt.time(19, 30)).at == at(2, 19, 30)
    assert eveningReminder(at(1, 13), helsinki, left, full, None) is None
