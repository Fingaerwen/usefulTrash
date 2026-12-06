"""The next meal and the cooking reminder (apps/diet/docs/plan.md AM16, 4o).

Finishing a meal stamps the moment you tapped Finish meal: its finish time. The next meal is the newest finish time
plus Between meals (the targets file's mealGapMin), so finishing a meal again moves it. The cooking reminder goes off
the settings' cookingReminderAheadMin before the next meal (an hour for you, SE1), unless that falls in the quiet
hours overnight (22:00 up to 07:00 for you: a cooking reminder at 00:30 is no use), or Between meals is that long or
shorter. Without Between meals in the targets file there's neither. Switched off in the settings, Today still says
the next meal.

Nothing here reads a database or the clock: now and the time zone are passed in.
"""

import datetime as dt
from dataclasses import dataclass

from ambrosia.rules.reminder import Reminder

title = "Start cooking"


@dataclass(frozen=True, slots=True)
class NextMeal:
    """When the next meal is, counted from the newest finish, and when its cooking reminder goes off."""

    finishedAt: dt.datetime  # the newest Finish meal tap, with its time zone
    at: dt.datetime  # finishedAt plus Between meals
    reminderAt: dt.datetime | None  # ahead of it. None when quiet, switched off, or with too little between meals
    quiet: bool  # no reminder because it would go off in the quiet hours


def isQuiet(moment: dt.datetime, zone: dt.tzinfo | None, hours: tuple[dt.time, dt.time] | None) -> bool:
    """True from the first time up to the second on the clock of `zone`, or this device's when it's None. Hours that
    wrap past midnight (22:00 to 07:00) and ones that don't (13:00 to 15:00) both work. None: never quiet."""
    if hours is None:
        return False
    start, end = hours
    clock = moment.astimezone(zone).time()
    return (clock >= start or clock < end) if start > end else start <= clock < end


def nextMeal(finishedAt: dt.datetime | None, gapMin: int | None, zone: dt.tzinfo | None,
             ahead: dt.timedelta | None, quietHours: tuple[dt.time, dt.time] | None) -> NextMeal | None:
    """The next meal after the newest finish (finishedAt + gapMin), and its cooking reminder `ahead` of it unless
    that's in the quiet hours, comes at or before the finish itself (a gap that short or shorter) or `ahead` is None
    (switched off in the settings). None without a finish or a meal gap."""
    if finishedAt is None or gapMin is None:
        return None
    at = finishedAt.astimezone(dt.UTC) + dt.timedelta(minutes=gapMin)  # real time, across summer time too
    if ahead is None:
        return NextMeal(finishedAt, at, None, False)
    remind = at - ahead
    quiet = remind > finishedAt and isQuiet(remind, zone, quietHours)  # a short gap has none anyway
    return NextMeal(finishedAt, at, None if quiet or remind <= finishedAt else remind, quiet)


def cookingReminder(meal: NextMeal | None, zone: dt.tzinfo | None) -> Reminder | None:
    """The next meal's cooking reminder: an hour before it, saying when it is. None when it has none. Whether it's
    still ahead is for the phone to check when it sets it, so a reminder that has gone off isn't touched again."""
    if meal is None or meal.reminderAt is None:
        return None
    return Reminder(meal.reminderAt, f"Your next meal is at {clockText(meal.at, zone)}.")


def nextMealText(meal: NextMeal, zone: dt.tzinfo | None) -> str:
    """Today's line (AM16.3, AM16.5): "Next meal 15:10, cooking reminder 14:10", "Next meal 23:10, no cooking
    reminder at night" when it would go off in the quiet hours, or "Next meal 12:40" alone with too little between
    meals or the cooking reminder switched off."""
    text = f"Next meal {clockText(meal.at, zone)}"
    if meal.reminderAt is not None:
        return f"{text}, cooking reminder {clockText(meal.reminderAt, zone)}"
    return f"{text}, no cooking reminder at night" if meal.quiet else text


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
