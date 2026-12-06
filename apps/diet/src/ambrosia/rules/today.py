"""A day as Today (and History's day editor) shows it (apps/diet/docs/plan.md 4a): what's left of the day's
target, the five meals with their finish times (AM16) and water (with what adds itself, AM12.4)."""

import datetime as dt
from dataclasses import dataclass, field

from ambrosia.rules.foods import LoggedFood, Values, mealsOn
from ambrosia.rules.targets import DayTargets


drinkWaterFrom: dt.date | None = dt.date(2026, 12, 3)  # Drinks add water on days from 3 Dec 2026 on, the day after
# Ambrosia 0.4-alpha's release (AM17.3, AM17.4). Days before keep their water


@dataclass(frozen=True, slots=True)
class DayWater:
    """A day's water and where it comes from (AM12.4): what you added with +250 ml or the pencil, the settings'
    shakeWaterMl for each protein shake that day outside Workout (AM15.3, 600 ml for you), their workoutWaterMl when
    Talon has a finished workout that counts (1.3 L for you), and the Drinks' ml (AM17.2). Only what you added is
    stored, the rest is worked out, so a deleted shake, drink or workout takes its water with it (AM12.5)."""

    byHandMl: int = 0
    shakes: int = 0
    workout: bool = False
    drinksMl: int = 0
    shakeWaterMl: int = 0  # what each shake adds, from the settings (SE1)
    workoutWaterMl: int = 0  # what the workout adds, from the settings (SE1)

    @property
    def shakesMl(self) -> int:
        return self.shakes * self.shakeWaterMl

    @property
    def workoutMl(self) -> int:
        return self.workoutWaterMl if self.workout else 0

    @property
    def totalMl(self) -> int:
        return self.byHandMl + self.shakesMl + self.workoutMl + self.drinksMl


@dataclass(frozen=True, slots=True)
class DayView:
    date: dt.date
    kind: str  # training or rest (AM3.2)
    targets: DayTargets | None  # None before any targets file is imported
    eaten: Values
    meals: dict[str, tuple[LoggedFood, ...]] = field(default_factory=dict)  # meal -> what was eaten, in order
    waterMl: int = 0  # the day's total: what you added, and what shakes and Talon's workout add (AM12.4)
    waterTargetMl: int | None = None
    editable: bool = True  # the phone edits the last 7 days (AM5.5)
    targetsLater: bool = False  # no targets on this day, but a targets file applies from a later day
    ahead: bool = False  # a day after today (the day strip, AM12.1): food yes, water not yet, like Talon's steps
    water: "DayWater | None" = None  # where the day's water comes from (AM12.4)
    finishes: dict[str, dt.datetime] = field(default_factory=dict)  # meal -> its finish time (AM16)
    canFinish: bool = False  # today: Finish meal and Undo on its meals (AM16.4). Other days only show the times

    @property
    def shownMeals(self) -> tuple[str, ...]:
        """The meal cards to show (AM15.2): no Workout on a rest day, unless something is logged under it or it was
        finished (AM16.5)."""
        keep = "workout" if self.meals.get("workout") or "workout" in self.finishes else None
        return mealsOn(self.kind, keep)

    @property
    def leftKcal(self) -> float | None:
        return None if self.targets is None else self.targets.kcal - self.eaten.kcal
