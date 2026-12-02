"""Everything Ambrosia changes, as rows (plan 3b: one write path). Each action builds the rows with the columns of
apps/diet/docs/plan.md 4e (ambrosia/tables.py) and hands them to the store in one go, so they're saved (and later
sent) together. The store stamps edit times. IDs follow 4e: a food from its barcode, Fineli or USDA number, a day's water
from the date, a meal's finish time from its day and meal (AM16), an applied bulk-check change from its check's
Sunday.

Every row an action makes fits the cloud's checks (cloud/003): names at most 200 characters, values per 100 g that
are possible, amounts and counts the cloud's columns can hold. A test sends such rows to a local copy of the cloud.
"""

import datetime as dt
from collections.abc import Callable, Sequence
from typing import Any, Protocol

from ambrosia.rules.bulkCheck import BlockCheck
from ambrosia.rules.foods import (Food, FoodProblem, checkValues, entryUnit, foodRowId, gramsFor, howMuch, meals,
                                  storedPortion)
from ambrosia.rules.shake import ShakeValues, checkShake, placeholder, shakeFood, shakeFoodId, withProtein
from ambrosia.rules.targets import BulkCheckSettings, macroGrams, targetsFromJson
from ambrosia.state import AmbrosiaState
from ambrosia.tables import mealFinishes, targetChanges, water
from usefulShared.tables import dayRowId, newRowId

maxWaterMl = 20_000  # a day's total
maxNameLength = 200  # a food's name and brand, as the cloud keeps them (cloud/003)


class ActionRefused(Exception):
    """An entry that can't be saved, in plain words for the screen."""


class RowStore(Protocol):
    async def saveRows(self, edits: Sequence[tuple[str, dict[str, Any]]]) -> list[dict[str, Any]]: ...


def waterRowId(userId: str, date: dt.date) -> str:
    """A day's water row ID, made like every one-per-day row: the phone and the PC view adding water the same day
    write one row."""
    return dayRowId(water, userId, date=date)


def mealFinishRowId(userId: str, date: dt.date, meal: str) -> str:
    """A meal's finish time row ID (AM16.4): one per meal a day, so the phone and the PC view finishing the same meal
    write one row."""
    return dayRowId(mealFinishes, userId, date=date, meal=meal)


def foodRow(food: Food, foodId: str, userId: str) -> dict[str, Any]:
    """A foods row (4e). Values are kept to the precision the cloud keeps: kcal to 0.1, grams to 0.01."""
    values = food.per100
    return {"id": foodId, "userId": userId, "deleted": False, "source": food.source, "barcode": food.barcode or None,
            "usdaId": food.usdaId, "name": _text(food.name), "brand": _text(food.brand) or None, "unit": food.unit,
            "kcal": round(values.kcal, 1), "proteinG": round(values.proteinG, 2), "fatG": round(values.fatG, 2),
            "carbsG": round(values.carbsG, 2), "servingG": _size(food.servingG), "packG": _size(food.packG),
            "fineliId": food.fineliId}


def _text(value: str) -> str:
    """A name or brand as the cloud keeps it: trimmed, at most 200 characters."""
    return value.strip()[:maxNameLength].strip()


def _size(value: float | None) -> float | None:
    """A serving or pack size to 0.1 g, or nothing if it isn't one the cloud keeps (above 0, at most 10 kg)."""
    return round(value, 1) if value and 0 < round(value, 1) <= 10_000 else None


class AmbrosiaActions:
    def __init__(self, store: RowStore, state: AmbrosiaState, userId: str, clock: Callable[[], dt.datetime]):
        self.store = store
        self.state = state
        self.userId = userId
        self.clock = clock

    def _foodId(self, food: Food) -> str:
        return food.foodId or foodRowId(self.userId, food.barcode, food.usdaId, food.fineliId) or newRowId()

    # --- Food --------------------------------------------------------------------------------

    async def logFood(self, date: dt.date, meal: str, food: Food, portion: str, count: float,
                      savedAs: Food | None = None) -> str:
        """Logs what you ate. A food you haven't used before becomes one of your foods in the same save, as savedAs
        when the log's values differ from the food's (a shake's protein, AM12.3). Millilitres on a food per 100 g is
        kept as grams in ml (AM17.1). Returns the log's ID."""
        if meal not in meals:
            raise ActionRefused("That isn't one of the day's meals.")
        try:
            checkValues(food.per100)
            grams = gramsFor(food, portion, count)
        except FoodProblem as problem:
            raise ActionRefused(str(problem)) from None
        _checkCount(portion, count)
        foodId = self._foodId(food)
        edits: list[tuple[str, dict[str, Any]]] = []
        existing = self.state.row("foods", foodId)
        if existing is None or existing["deleted"]:
            edits.append(("foods", foodRow(savedAs or food, foodId, self.userId)))
        logId = newRowId()
        values = food.per100
        edits.append(("foodLogs", {
            "id": logId, "userId": self.userId, "deleted": False, "date": date, "meal": meal,
            "loggedAt": self.clock(), "foodId": foodId, "portion": storedPortion(portion),
            "portionCount": None if storedPortion(portion) == "grams" else round(float(count), 2), "grams": grams,
            "name": _text(food.name), "brand": _text(food.brand) or None, "unit": entryUnit(food.unit, portion),
            "kcal": round(values.kcal, 1),
            "proteinG": round(values.proteinG, 2), "fatG": round(values.fatG, 2), "carbsG": round(values.carbsG, 2)}))
        await self.store.saveRows(edits)
        return logId

    async def copyMeal(self, logIds: Sequence[str], date: dt.date, meal: str) -> int:
        """Copy a meal (AM14.2): the same foods and amounts again, each entry as it was logged (its values, amount
        and portion, a shake with its own protein), into `meal` on `date`, in the same order. Its foods are yours
        already, so only new food logs are written, in one save. Returns how many."""
        if meal not in meals:
            raise ActionRefused("That isn't one of the day's meals.")
        rows = [row for row in (self.state.row("foodLogs", logId) for logId in logIds)
                if row is not None and not row["deleted"]]
        if not rows:
            raise ActionRefused("That meal is gone.")
        now = self.clock()
        await self.store.saveRows([("foodLogs", dict(row, id=newRowId(), date=date, meal=meal,
                                                     loggedAt=now + dt.timedelta(microseconds=index)))
                                   for index, row in enumerate(rows)])
        return len(rows)

    async def saveLabel(self, food: Food) -> Food:
        """A food typed from its label (AM2.3), saved as one of your foods so the next scan finds it. A barcode's
        food keeps its ID, so typing over a wrong Open Food Facts entry corrects it."""
        if not food.name.strip():
            raise ActionRefused("Give the food a name.")
        if food.unit not in ("g", "ml"):
            raise ActionRefused("A label's values are per 100 g, or per 100 ml for a drink.")
        try:
            checkValues(food.per100)
        except FoodProblem as problem:
            raise ActionRefused(str(problem)) from None
        for size, what in ((food.servingG, "serving"), (food.packG, "pack")):
            if size is not None and not 0 < size <= 10_000:
                raise ActionRefused(f"The {what} size must be above 0 and at most 10 kg.")
        foodId = self._foodId(food)
        saved = Food(foodId, "label", food.name.strip(), food.per100, food.brand.strip(), food.barcode, None,
                     food.unit, food.servingG, food.packG)
        await self.store.saveRows([("foods", foodRow(saved, foodId, self.userId))])
        return saved

    async def changeLog(self, logId: str, meal: str, portion: str, count: float) -> None:
        """Changes how much of a food you ate, or the meal. Servings and packs keep the size they had when logged.
        Millilitres keeps it in ml, anything else in the food's own unit (AM17.1)."""
        row = self.state.row("foodLogs", logId)
        if row is None or row["deleted"]:
            raise ActionRefused("That entry is gone.")
        if meal not in meals or portion not in howMuch:
            raise ActionRefused("That isn't one of the day's meals.")
        stored = self.state.foods.get(row["foodId"])
        unit = entryUnit(stored.unit if stored else row["unit"], portion)
        unitGrams = row["grams"] / row["portionCount"] if row["portion"] != "grams" and row["portionCount"] else None
        if portion in ("grams", "millilitres"):
            grams = count
        elif portion == row["portion"] and unitGrams:
            grams = count * unitGrams
        else:
            food = self.state.foods.get(row["foodId"])
            if food is None:
                raise ActionRefused("This food isn't among your foods any more: give the amount in grams.")
            try:
                grams = gramsFor(food, portion, count)
            except FoodProblem as problem:
                raise ActionRefused(str(problem)) from None
        grams = round(grams, 1)
        if not 0 < grams <= 10_000:
            raise ActionRefused("The amount must be above 0 and at most 10 kg.")
        _checkCount(portion, count)
        portion = storedPortion(portion)
        await self.store.saveRows([("foodLogs", dict(row, meal=meal, portion=portion, grams=grams, unit=unit,
                                                     portionCount=None if portion == "grams" else round(count, 2)))])

    # --- The protein shake (AM12.3) ----------------------------------------------------------

    def _shake(self) -> Food:
        """Your shake as saved, or with the placeholders until you set its values."""
        foodId = shakeFoodId(self.userId)
        return self.state.foods.get(foodId) or shakeFood(foodId, placeholder)

    async def saveShake(self, values: ShakeValues) -> None:
        """The shake's values a serving, set in the app. Shakes already logged keep the values they had."""
        try:
            checkShake(values)
            food = shakeFood(shakeFoodId(self.userId), values)
            checkValues(food.per100)
        except FoodProblem as problem:
            raise ActionRefused(str(problem)) from None
        await self.store.saveRows([("foods", foodRow(food, food.foodId, self.userId))])

    async def logShake(self, date: dt.date, meal: str, proteinG: float) -> str:
        """One shake with this flavour's protein, the rest as set. The shake itself keeps its saved values."""
        shake = self._shake()
        try:
            food = withProtein(shake, proteinG)
        except FoodProblem as problem:
            raise ActionRefused(str(problem)) from None
        return await self.logFood(date, meal, food, "servings", 1, savedAs=shake)

    async def changeShake(self, logId: str, meal: str, proteinG: float) -> None:
        """A logged shake's protein or meal changed. Its other values stay as they were logged."""
        row = self.state.row("foodLogs", logId)
        if row is None or row["deleted"]:
            raise ActionRefused("That entry is gone.")
        if meal not in meals:
            raise ActionRefused("That isn't one of the day's meals.")
        if not 0 <= proteinG <= row["grams"]:
            raise ActionRefused(f"A shake's protein must be between 0 and the {row['grams']:g} g of powder.")
        await self.store.saveRows([("foodLogs", dict(row, meal=meal,
                                                     proteinG=round(proteinG * 100 / row["grams"], 2)))])

    async def deleteLog(self, logId: str) -> None:
        row = self.state.row("foodLogs", logId)
        if row is not None and not row["deleted"]:
            await self.store.saveRows([("foodLogs", dict(row, deleted=True))])

    # --- Finishing a meal (AM16) --------------------------------------------------------------

    async def finishMeal(self, date: dt.date, meal: str) -> None:
        """Finish meal: now is the meal's finish time. One per meal a day (AM16.4), so finishing it after an Undo
        brings the same row back with the new time."""
        if meal not in meals:
            raise ActionRefused("That isn't one of the day's meals.")
        rowId = mealFinishRowId(self.userId, date, meal)
        existing = self.state.row("mealFinishes", rowId) or {}
        await self.store.saveRows([("mealFinishes", {**existing, "id": rowId, "userId": self.userId, "deleted": False,
                                                     "date": date, "meal": meal, "finishedAt": self.clock()})])

    async def undoFinish(self, date: dt.date, meal: str) -> None:
        """Undo on a finished meal (AM16.4): its finish time is deleted, so the next meal counts from the one before."""
        row = self.state.row("mealFinishes", mealFinishRowId(self.userId, date, meal))
        if row is not None and not row["deleted"]:
            await self.store.saveRows([("mealFinishes", dict(row, deleted=True))])

    # --- Water (AM2.6) -----------------------------------------------------------------------

    async def setWater(self, date: dt.date, ml: int) -> None:
        if isinstance(ml, bool) or not isinstance(ml, int) or not 0 <= ml <= maxWaterMl:
            raise ActionRefused(f"Water must be a whole number of ml from 0 to {maxWaterMl:,}.")
        rowId = waterRowId(self.userId, date)
        existing = self.state.row("water", rowId) or {}
        await self.store.saveRows([("water", {**existing, "id": rowId, "userId": self.userId, "deleted": False,
                                              "date": date, "ml": ml})])

    async def addWater(self, date: dt.date, ml: int) -> None:
        await self.setWater(date, min(maxWaterMl, self.state.water.get(date, 0) + ml))

    # --- Targets (AM3.1, 4f) -----------------------------------------------------------------

    async def importTargets(self, data: Any, today: dt.date) -> str:
        """Imports a checked targets file. It applies from today."""
        if targetsFromJson(data).targets is None:
            raise ActionRefused("This targets file has problems: fix them first.")
        importId = newRowId()
        await self.store.saveRows([("dietTargets", {"id": importId, "userId": self.userId, "deleted": False,
                                                    "importedAt": self.clock(), "effectiveDate": today,
                                                    "targetsJson": data})])
        return importId

    # --- The bulk check (4g) -----------------------------------------------------------------

    async def applyChange(self, check: BlockCheck, settings: BulkCheckSettings, importId: str, today: dt.date) -> None:
        """A check's suggestion applied: its kcal on training and rest days alike, the file's macro taking the
        grams, from today, onto the import in effect. A check makes one change at most: its row ID comes from the
        check's Sunday, so applying it again (after an Undo) brings the same row back."""
        chosen = check.chosen
        if chosen is None:
            raise ActionRefused("This check doesn't suggest a change.")
        rowId = dayRowId(targetChanges, self.userId, checkDate=check.checkDate)
        existing = self.state.row("targetChanges", rowId) or {}
        await self.store.saveRows([("targetChanges", {
            **existing, "id": rowId, "userId": self.userId, "deleted": False, "checkDate": check.checkDate,
            "fromDate": today, "targetsImportId": importId, "reason": chosen.reason, "kcalChange": chosen.kcal,
            "macro": settings.changeMacro, "macroChangeG": macroGrams(chosen.kcal, settings.changeMacro),
            "blockAvgKg": check.block.averageKg, "blockWeighIns": check.block.weighIns,
            "comparedStart": chosen.compared.start, "comparedAvgKg": chosen.compared.averageKg,
            "comparedWeighIns": chosen.compared.weighIns, "rateKgPerWeek": chosen.rateKgPerWeek})])

    async def undoChange(self, checkDate: dt.date) -> None:
        """Undoing an applied change deletes it, as if it never happened (4g)."""
        row = self.state.row("targetChanges", dayRowId(targetChanges, self.userId, checkDate=checkDate))
        if row is not None and not row["deleted"]:
            await self.store.saveRows([("targetChanges", dict(row, deleted=True))])


def _checkCount(portion: str, count: float) -> None:
    """A count of servings or packs is kept to 0.01, so it must be at least that."""
    if storedPortion(portion) != "grams" and round(float(count), 2) <= 0:
        raise ActionRefused("A number of servings or packs must be at least 0.01.")
