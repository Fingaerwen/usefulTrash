"""The facts, worked out from every row (plan 3b, F10.1): your foods, what you ate, when you finished each meal,
water, the targets files and the changes applied to them, and from Talon its plans, the days you trained, its
workouts (read with Talon's own rules, usefulShared.training) and your weigh-ins. Everything the screens show is
recalculated from these. Nothing derived is stored.

Rows are plain dicts with the columns of apps/diet/docs/plan.md 4e (and Talon's own for its tables).
"""

import datetime as dt
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from ambrosia.rules.bulkCheck import BlockCheck, Comparison, latestCheck, nextCheckDate
from ambrosia.rules.foods import (
    Food,
    LoggedFood,
    UsedFood,
    addsDrinkWater,
    addsShakeWater,
    byMeal,
    dayTotal,
    foodFromRow,
    loggedFromRow,
    yourFoods,
)
from ambrosia.rules.history import readableFiles
from ambrosia.rules.targets import (
    AppliedChange,
    BulkCheckSettings,
    DayTargets,
    TargetsImport,
    changesFromRows,
    dayKind,
    importInEffect,
    importsFromRows,
    planWeekFromRow,
    targetsOn,
    trainedDays,
)
from ambrosia.rules.shake import isShake
from ambrosia.rules.today import DayView, DayWater, drinkWaterFrom
from ambrosia.settings import AmbrosiaSettings, loadSettings
from ambrosia.rules.week import WeekView, weekView, weighIns
from usefulShared.training.schedule import LoggedWorkout, isFinished
from usefulShared.training.workouts import importedPlans, loggedExercises, loggedWorkouts



@dataclass(frozen=True, slots=True)
class TargetsView:
    """The Targets tab (4a): the file in effect, today's targets for both kinds of day, the bulk check's dates
    and the changes applied."""

    name: str | None  # the file's name. None before any import
    importedAt: dt.datetime | None
    trainingDay: DayTargets | None
    restDay: DayTargets | None
    waterMl: int | None
    firstBlockStart: dt.date | None  # None: the bulk check is off
    changes: tuple[AppliedChange, ...]
    mealGapMin: int | None = None  # from finishing a meal to the next (AM16)


@dataclass(frozen=True, slots=True)
class BulkCheckView:
    """The bulk check (4g) as Today's banner and the Targets tab show it."""

    check: BlockCheck | None  # the newest check day's outcome by today. None before the first block ends
    suggestion: Comparison | None  # the change it suggests, while it's neither applied nor dismissed
    applied: bool  # the newest check's change is applied
    nextCheck: dt.date
    settings: BulkCheckSettings
    importId: str  # the targets import a change goes onto: the one in effect today


@dataclass(frozen=True, slots=True)
class HistoryDay:
    date: dt.date
    kcal: float
    targetKcal: int | None
    entries: int


class AmbrosiaState:
    def __init__(self, settings: AmbrosiaSettings | None = None):
        self.settings = settings or loadSettings()  # the water shakes and Talon's workouts add (SE1)
        self.rows: dict[str, dict[str, dict[str, Any]]] = {}
        self.foods: dict[str, Food] = {}
        self.logs: list[LoggedFood] = []
        self.finishes: dict[tuple[dt.date, str], dt.datetime] = {}  # (day, meal) -> its finish time (AM16)
        self.water: dict[dt.date, int] = {}
        self.imports: list[TargetsImport] = []
        self.changes: list[AppliedChange] = []
        self.plans = []
        self.trained: set[dt.date] = set()
        self.workouts: list[LoggedWorkout] = []  # Talon's, each with whether it counts (WD4.1), for water (AM12.4)
        self.weights: dict[dt.date, float] = {}
        self.userId = ""  # whose rows these are, set when signed in: the shake's ID comes from it (AM12.3)
        self.drinksFrom: dt.date | None = drinkWaterFrom  # the first day Drinks add water (AM17.3)
        self._planCache: dict = {}  # Talon's plans read once per version

    def load(self, rowsByTable: Mapping[str, Iterable[dict[str, Any]]]) -> None:
        """Takes in every row of every table and works out the facts again."""
        self.rows = {name: {row["id"]: row for row in rows} for name, rows in rowsByTable.items()}
        self.foods = {row["id"]: foodFromRow(row) for row in self._live("foods")}
        self.logs = [loggedFromRow(row) for row in self._live("foodLogs")]
        self.finishes = {(row["date"], row["meal"]): row["finishedAt"] for row in self._live("mealFinishes")}
        self.water = {row["date"]: row["ml"] for row in self._live("water")}
        self.imports = importsFromRows(self._live("dietTargets"))
        self.changes = changesFromRows(self._live("targetChanges"))
        self.plans = [plan for plan in (planWeekFromRow(row) for row in self._live("plans")) if plan is not None]
        self.trained = trainedDays(self._live("exerciseLogs"))
        talonPlans, _ = importedPlans(self.rows.get("plans", {}).values(), self._planCache)
        self.workouts = loggedWorkouts(self.rows.get("sessions", {}).values(), talonPlans,
                                       loggedExercises(self.rows.get("exerciseLogs", {}).values()))
        self.weights = weighIns(self._live("bodyWeight"))

    def _live(self, table: str) -> list[dict[str, Any]]:
        return [row for row in self.rows.get(table, {}).values() if not row.get("deleted")]

    def row(self, table: str, rowId: str) -> dict[str, Any] | None:
        return self.rows.get(table, {}).get(rowId)

    # --- A day ---------------------------------------------------------------------------------

    def dayKind(self, date: dt.date) -> str:
        return dayKind(self.plans, self.trained, date)

    def targetsFor(self, date: dt.date, kind: str | None = None) -> DayTargets | None:
        return targetsOn(self.imports, self.changes, date, kind or self.dayKind(date))

    def waterTarget(self, date: dt.date) -> int | None:
        found = importInEffect(self.imports, date)
        return found.targets.waterMl if found else None

    def dayWater(self, date: dt.date, today: dt.date) -> DayWater:
        """A day's water (AM12.4): what you added, the shakes that day outside Workout (AM15.3), Talon's workout
        once it's finished (Finish tapped, or the day over) and counts (WD4.1), and the day's Drinks (AM17.2)."""
        shakes = sum(1 for log in self.logs if log.date == date and self._shakeWithWater(log))
        workout = any(workout.date == date and workout.counts and isFinished(workout, today)
                      for workout in self.workouts)
        drinks = sum(log.grams for log in self.logs if log.date == date and addsDrinkWater(log, self.drinksFrom))
        return DayWater(self.water.get(date, 0), shakes, workout, round(drinks), self.settings.shakeWaterMl,
                        self.settings.workoutWaterMl)

    def _shakeWithWater(self, log: LoggedFood) -> bool:
        return isShake(log.foodId, self.userId) and addsShakeWater(log.meal)

    def dayView(self, date: dt.date, today: dt.date, editable: bool = True, ahead: bool = False) -> DayView:
        kind = self.dayKind(date)
        targets = self.targetsFor(date, kind)
        later = targets is None and any(found.effectiveDate > date for found in self.imports)
        water = self.dayWater(date, today)
        finishes = {meal: at for (day, meal), at in self.finishes.items() if day == date}
        return DayView(date, kind, targets, dayTotal(self.logs, date), byMeal(self.logs, date),
                       waterMl=water.totalMl, waterTargetMl=self.waterTarget(date), editable=editable,
                       targetsLater=later, ahead=ahead, water=water, finishes=finishes,
                       canFinish=editable and date == today)

    def newestFinish(self) -> dt.datetime | None:
        """The newest finish time of all, whichever meal and day: the next meal counts from it (AM16)."""
        return max(self.finishes.values(), default=None)

    def weekView(self, monday: dt.date, today: dt.date) -> WeekView:
        return weekView(monday, today, self.logs, self.dayKind, self.targetsFor, self.weights)

    # --- Your foods ----------------------------------------------------------------------------

    def yourFoods(self) -> list[UsedFood]:
        return yourFoods(self.foods.values(), self.logs)

    def foodWithBarcode(self, barcode: str) -> Food | None:
        return next((food for food in self.foods.values() if food.barcode == barcode), None)

    # --- Targets and History -------------------------------------------------------------------

    def targetsView(self, today: dt.date) -> TargetsView:
        found = importInEffect(self.imports, today)
        if found is None:
            return TargetsView(None, None, None, None, None, None, ())
        settings = found.targets.bulkCheck
        return TargetsView(found.targets.name, found.importedAt, self.targetsFor(today, "training"),
                           self.targetsFor(today, "rest"), found.targets.waterMl,
                           settings.firstBlockStart if settings else None,
                           tuple(sorted((change for change in self.changes if change.targetsImportId == found.importId),
                                        key=lambda change: change.fromDate)), found.targets.mealGapMin)

    def bulkCheckView(self, today: dt.date, dismissed: dt.date | None) -> BulkCheckView | None:
        """The newest check day's outcome and its suggestion (4g). dismissed is the check day whose suggestion
        you tapped Not now on, on this device. None when the check is off."""
        found = importInEffect(self.imports, today)
        if found is None or found.targets.bulkCheck is None:
            return None
        check = latestCheck(self.imports, self.changes, self.weights, today)
        applied = check is not None and any(change.checkDate == check.checkDate for change in self.changes)
        chosen = check.chosen if check is not None else None
        suggestion = chosen if chosen is not None and not applied and dismissed != check.checkDate else None
        return BulkCheckView(check, suggestion, applied, nextCheckDate(self.imports, today), found.targets.bulkCheck,
                             found.importId)

    def historyFiles(self, today: dt.date) -> dict[str, str]:
        """The readable history for the backups and Export CSV (AM5.6): food.csv and days.csv."""
        dates = (set(self.water) | {log.date for log in self.logs
                                    if self._shakeWithWater(log) or addsDrinkWater(log, self.drinksFrom)}
                 | {workout.date for workout in self.workouts})
        water = {date: self.dayWater(date, today).totalMl for date in dates}  # with what adds itself (AM12.4)
        return readableFiles(self.logs, water, self.dayKind, self.targetsFor, today)

    def historyDays(self, month: dt.date, today: dt.date) -> list[HistoryDay]:
        """A month's days up to today, newest first, with what was eaten (AM5.5)."""
        first = month.replace(day=1)
        nextMonth = (first + dt.timedelta(days=32)).replace(day=1)
        days = []
        date = min(today, nextMonth - dt.timedelta(days=1))
        while date >= first:
            eaten = [log for log in self.logs if log.date == date]
            target = self.targetsFor(date)
            days.append(HistoryDay(date, sum(log.values.kcal for log in eaten), target.kcal if target else None,
                                   len(eaten)))
            date -= dt.timedelta(days=1)
        return days
