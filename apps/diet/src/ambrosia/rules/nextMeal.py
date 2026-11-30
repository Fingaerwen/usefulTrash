"""The next meal and the cooking reminder (apps/diet/docs/plan.md AM16, 4o).

Finishing a meal stamps the moment you tapped Finish meal. The next meal is that moment plus the targets file's
mealGapMin, counted from the newest finish of all, so finishing a meal again moves it. The cooking reminder goes
off an hour before the next meal, unless that's already past or falls overnight, from 22:00 up to 07:00 (your
choice: a cooking reminder at 00:30 is no use). Without a meal gap in the targets file there's neither.

Nothing here reads a database or the clock: now and the time zone are passed in.
"""

import datetime as dt
from dataclasses import dataclass

from ambrosia.rules.reminder import Reminder

cookAhead = dt.timedelta(hours=1)  # the reminder goes off this long before the next meal
quietFrom = dt.time(22, 0)  # no reminder from here...
quietUntil = dt.time(7, 0)  # ...up to here
title = "Start cooking"


@dataclass(frozen=True, slots=True)
class NextMeal:
    """When the next meal is, counted from the newest finish, and when its cooking reminder goes off."""

    finishedAt: dt.datetime  # the newest Finish meal tap, with its time zone
    at: dt.datetime  # finishedAt plus the meal gap
    reminderAt: dt.datetime | None  # an hour before. None when that's overnight (quiet) or was already past
    quiet: bool  # no reminder because it would go off overnight


def isQuiet(moment: dt.datetime, zone: dt.tzinfo | None) -> bool:
    """True from 22:00 up to 07:00 on the clock of `zone`, or this device's when it's None."""
    clock = moment.astimezone(zone).time()
    return clock >= quietFrom or clock < quietUntil


def nextMeal(finishedAt: dt.datetime | None, gapMin: int | None, zone: dt.tzinfo | None) -> NextMeal | None:
    """The next meal after the newest finish (finishedAt + gapMin), and its cooking reminder an hour before unless
    that's overnight or comes at or before the finish itself (a gap of an hour or less). None without a finish or a
    meal gap."""
    if finishedAt is None or gapMin is None:
        return None
    at = finishedAt.astimezone(dt.UTC) + dt.timedelta(minutes=gapMin)  # real time, across summer time too
    remind = at - cookAhead
    quiet = isQuiet(remind, zone)
    return NextMeal(finishedAt, at, None if quiet or remind <= finishedAt else remind, quiet)


def cookingReminder(now: dt.datetime, zone: dt.tzinfo | None, meal: NextMeal | None) -> Reminder | None:
    """The cooking reminder to set now: the next meal's, while it's still ahead. None otherwise, which cancels the
    one set before."""
    if meal is None or meal.reminderAt is None or meal.reminderAt <= now:
        return None
    return Reminder(meal.reminderAt, f"Your next meal is at {clockText(meal.at, zone)}.")


def clockText(moment: dt.datetime, zone: dt.tzinfo | None) -> str:
    """15:10 on the clock of `zone`, or this device's when it's None."""
    return moment.astimezone(zone).strftime("%H:%M")


def showsOn(meal: NextMeal | None, now: dt.datetime, zone: dt.tzinfo | None) -> bool:
    """Today shows the next meal while it's still ahead or the newest finish was today, so a late snack's 01:30
    doesn't hang around into the next day."""
    if meal is None:
        return False
    return now < meal.at or meal.finishedAt.astimezone(zone).date() == now.astimezone(zone).date()


def gapText(gapMin: int) -> str:
    """3 h, 3 h 30 min, 45 min."""
    hours, minutes = divmod(gapMin, 60)
    return " ".join(([f"{hours} h"] if hours else []) + ([f"{minutes} min"] if minutes else []))
