"""The evening reminder of what's left of the day's food (apps/diet/docs/plan.md AM14.3, 4m).

One phone notification at the settings' eveningReminderAt (20:00 for you, SE1), "720 kcal and 35 g protein left
today", set again whenever what it would say changes. Before that time with kcal still left today, it's tonight's.
Once today's target is hit, or after that time, it's tomorrow's, with whatever of tomorrow's target is left (all of
it, unless you've logged food ahead). So a day you log nothing still gets one, and it moves as soon as you log
something. Without targets there's none, and none when the settings switch it off.

Nothing here reads a database or the clock: now and the time zone are passed in.
"""

import datetime as dt
from dataclasses import dataclass

from ambrosia.rules.foods import Values
from ambrosia.rules.today import DayView

title = "Food left today"


@dataclass(frozen=True, slots=True)
class Reminder:
    """When the reminder goes off and what it says."""

    at: dt.datetime  # with its time zone
    body: str


def leftOf(day: DayView) -> Values | None:
    """What's left of a day's kcal and protein (fat and carbs aren't in the reminder). None without targets."""
    if day.targets is None:
        return None
    return Values(day.targets.kcal - day.eaten.kcal, day.targets.proteinG - day.eaten.proteinG)


def leftText(left: Values) -> str:
    """ "720 kcal and 35 g protein left today", or "720 kcal left today" once the protein is in."""
    protein = round(left.proteinG)
    return f"{round(left.kcal):,} kcal" + (f" and {protein} g protein" if protein >= 1 else "") + " left today"


def _localAt(date: dt.date, zone: dt.tzinfo | None, at: dt.time) -> dt.datetime:
    """`at` on `date` in `zone`, or on this device's clock when it's None, with summer time where it applies."""
    moment = dt.datetime.combine(date, at)
    return moment.astimezone() if zone is None else moment.replace(tzinfo=zone)


def eveningReminder(now: dt.datetime, zone: dt.tzinfo | None, todayLeft: Values | None,
                    tomorrowLeft: Values | None, at: dt.time | None) -> Reminder | None:
    """The next reminder at `at`: tonight's while today has kcal left and it isn't that time yet, otherwise
    tomorrow's. None when the day it would be for has no targets or nothing left, or `at` is None (switched off)."""
    if at is None:
        return None
    today = now.astimezone(zone).date()
    tonight = _localAt(today, zone, at)
    if now < tonight and todayLeft is not None and round(todayLeft.kcal) >= 1:
        return Reminder(tonight, leftText(todayLeft))
    if tomorrowLeft is not None and round(tomorrowLeft.kcal) >= 1:
        return Reminder(_localAt(today + dt.timedelta(days=1), zone, at), leftText(tomorrowLeft))
    return None
