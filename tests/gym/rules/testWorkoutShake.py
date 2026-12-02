"""Tests for the workout shake reminder's days (NT1.4, gym/rules/workoutShake.py): 04:30 on each day the plan in
effect has a session, the flex day included, sent to the phone as `date:weekdays` parts. Days are counted from
Monday 5 Oct 2026."""

import datetime as dt

from gym.rules.workoutShake import sessionWeekdays, shakeAt, shakeDays, shakeDaysText, shakeText, shakeTitle
from usefulShared.training.schedule import PlanStart, ScheduleDay

monday = dt.date(2026, 10, 5)
workoutDay, restDay = ScheduleDay("Upper", isRest=False), ScheduleDay("Rest", isRest=True)
mondayToSaturday = (*(workoutDay,) * 5, ScheduleDay("Flex", isRest=False, makeUp=(0, 2)), restDay)
pushPullLegs = (workoutDay, restDay, workoutDay, restDay, workoutDay, ScheduleDay("Flex", isRest=False, makeUp=(0,)),
                restDay)


def day(n: int) -> dt.date:
    return monday + dt.timedelta(days=n)


def plan(planImportId: str, startDay: int, days=mondayToSaturday, importedHour: int = 8) -> PlanStart:
    importedAt = dt.datetime.combine(day(startDay), dt.time(importedHour), tzinfo=dt.UTC)
    return PlanStart(planImportId, day(startDay), importedAt, days, 5)


def testTheReminderSaysWhatYouAskedFor():
    assert shakeAt == (4, 30)
    assert shakeTitle == "Workout shake"
    assert shakeText == "Workout shake: 45 g protein, 40 g malto, 1 tbsp creatine, 1 caffeine tablet, 600 ml water."


def testEveryDayWithASessionTheFlexDayIncluded():
    assert sessionWeekdays(plan("p1", 0)) == (1, 2, 3, 4, 5, 6)
    assert sessionWeekdays(plan("p1", 0, pushPullLegs)) == (1, 3, 5, 6)


def testTodaysPlanFromTheDayItTookEffect():
    """The first date is the plan's own, so the text stays the same from day to day and only a plan change sets the
    phone's reminder again."""
    plans = [plan("p1", 0)]
    assert shakeDays(plans, day(9)) == ((day(0), (1, 2, 3, 4, 5, 6)),)
    assert shakeDaysText(shakeDays(plans, day(9))) == "2026-10-05:1,2,3,4,5,6"
    assert shakeDaysText(shakeDays(plans, day(10))) == shakeDaysText(shakeDays(plans, day(9)))


def testAPlanTakingEffectTomorrowIsAlreadyIn():
    """Imported after today's workout, a plan takes effect tomorrow. Its days are sent today, so tomorrow's 04:30
    follows it even if the app isn't opened first."""
    plans = [plan("p1", 0), plan("p2", 10, pushPullLegs)]
    assert shakeDays(plans, day(9)) == ((day(0), (1, 2, 3, 4, 5, 6)), (day(10), (1, 3, 5, 6)))
    assert shakeDaysText(shakeDays(plans, day(9))) == "2026-10-05:1,2,3,4,5,6;2026-10-15:1,3,5,6"
    assert shakeDays(plans, day(10)) == ((day(10), (1, 3, 5, 6)),)  # once it's in effect, the old one is gone


def testOlderPlansAreLeftOut():
    plans = [plan("p1", 0, pushPullLegs), plan("p2", 7)]
    assert shakeDays(plans, day(12)) == ((day(7), (1, 2, 3, 4, 5, 6)),)


def testTheLaterImportWinsATie():
    plans = [plan("p1", 7, pushPullLegs, importedHour=8), plan("p2", 7, importedHour=9)]
    assert shakeDays(plans, day(7)) == ((day(7), (1, 2, 3, 4, 5, 6)),)


def testANewPlanWithTheSameDaysAddsNothing():
    plans = [plan("p1", 0), plan("p2", 10)]
    assert shakeDays(plans, day(9)) == ((day(0), (1, 2, 3, 4, 5, 6)),)


def testOnlyAPlanStartingLaterStartsOnItsDay():
    """The phone keeps no reminder before the first date."""
    assert shakeDaysText(shakeDays([plan("p1", 3)], day(2))) == "2026-10-08:1,2,3,4,5,6"


def testNoPlanNoReminder():
    assert shakeDays([], day(0)) == ()
    assert shakeDaysText(()) is None
    assert shakeDaysText(((day(0), ()),)) is None  # no day with a session stops it too
