"""The workout shake reminder (NT1.4): at 04:30 on each day your training plan has a session.

Pure logic: no screen, database, network or clock. A day has a session when the plan in effect that day doesn't
make it a rest day. The flex day always has one (a missed session, or its own bonus), so it counts.

The phone keeps the days itself (weighInNotify's shake slot), so the reminder goes off with the app closed and
after a reboot. It gets them as a short text: from each date on, the ISO weekdays with a session, like
`2026-11-30:1,2,3,4,5,6`. The first date is when today's plan took effect, so the text only changes when the plans
do, and a plan that takes effect tomorrow is already in it.
"""

import datetime as dt
from collections.abc import Iterable

from usefulShared.training.schedule import PlanStart, planInEffect

shakeAt = (4, 30)
shakeTitle = "Workout shake"
shakeText = "Workout shake: 45 g protein, 40 g malto, 1 tbsp creatine, 1 caffeine tablet, 600 ml water."


def sessionWeekdays(plan: PlanStart) -> tuple[int, ...]:
    """The plan's weekdays with a session, ISO numbered (1 = Monday … 7 = Sunday)."""
    return tuple(index + 1 for index, day in enumerate(plan.days) if not day.isRest)


def shakeDays(plans: Iterable[PlanStart], today: dt.date) -> tuple[tuple[dt.date, tuple[int, ...]], ...]:
    """From each date on, the weekdays the reminder goes off: today's plan from the day it took effect, then each
    plan that takes effect later. A plan with the same days as the one before adds nothing. Empty with no plan."""
    plans = list(plans)
    current = planInEffect(plans, today)
    later = sorted({plan.effectiveDate for plan in plans if plan.days and plan.effectiveDate > today})
    dates = ([current.effectiveDate] if current is not None else []) + later
    segments: list[tuple[dt.date, tuple[int, ...]]] = []
    for date in dates:
        weekdays = sessionWeekdays(planInEffect(plans, date))
        if not segments or segments[-1][1] != weekdays:
            segments.append((date, weekdays))
    return tuple(segments)


def shakeDaysText(segments: Iterable[tuple[dt.date, tuple[int, ...]]]) -> str | None:
    """The days as the phone keeps them, `2026-11-30:1,2,3,4,5,6;2026-12-03:1,2,3,4,5`. None when no day has a
    session, which stops the reminder."""
    segments = tuple(segments)
    if not any(weekdays for _, weekdays in segments):
        return None
    return ";".join(f"{date.isoformat()}:{','.join(str(day) for day in weekdays)}" for date, weekdays in segments)
