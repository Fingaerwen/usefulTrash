"""What Ambrosia's phone app and PC view share (plan 3b): the model, the facts, adding food, water, targets, the
bulk check's suggestion, History and the Problems page. Each mode adds where rows come from and go to
(phoneApp.py: the phone's database and sync, pcApp.py: the cloud), and signing in. Tests use a stand-in store
(tests/ambrosiaStandIn.py).
"""

import datetime as dt
import json
from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import Any

import flet as ft

from ambrosia.actions import ActionRefused, AmbrosiaActions
from ambrosia.model import AppModel, Found, LabelDraft, Picked, SearchResults, ShakeDraft, appName, appVersion
from ambrosia.rules.barcodes import cleanBarcode, isShopCode, weighedPack
from ambrosia.rules.foods import (
    Food,
    LoggedFood,
    PastMeal,
    UsedFood,
    Values,
    givenAs,
    mealsOn,
    mealsToCopy,
    searchYourFoods,
)
from ambrosia.rules.nextMeal import NextMeal, nextMeal, nextMealText, showsOn
from ambrosia.rules.shake import ShakeValues, isShake, loggedProtein, placeholder, shakeFoodId, shakeValues
from ambrosia.rules.targets import FileCheck, readTargetsFile, targetsFromJson
from ambrosia.rules.week import mondayOf
from ambrosia.sources.genericFoods import GenericFoods
from ambrosia.sources.openFoodFacts import FoodSourceError, OpenFoodFacts, Product
from ambrosia.sources.sKaupat import PageChanged, SKaupat
from ambrosia.settings import AmbrosiaSettings, loadSettings
from ambrosia.state import AmbrosiaState
from ambrosia.tables import appSchema
from usefulShared.backup.backupJob import lastBackupText
from usefulShared.platform.appLog import AppLog
from usefulShared.platform.problems import LogFacts, SyncFacts, problemsReport

waterStepMl = 250  # the water card's +250 ml (4a)
phoneEditableDays = 7  # History: the phone edits the last 7 days (AM5.5)


class AmbrosiaBase:
    """The shared part of both controllers."""

    mode = "phone"  # or "pc": the PC view has no scanner and no packaged-food search by name (AM5.2)
    zone: dt.tzinfo | None = None  # the clock finish times and the next meal are shown on. None: this device's own
    menuItems: tuple[str, ...] = ("history", "importTargets", "problems", "signOut")  # the ⋮ menu (4a)

    def __init__(self, config: dict[str, str], services: Any, log: AppLog, clock: Callable[[], dt.datetime],
                 localToday: Callable[[], dt.date], foodSource: OpenFoodFacts | None = None,
                 genericFoods: GenericFoods | None = None, shopSource: SKaupat | None = None,
                 settings: AmbrosiaSettings | None = None):
        self.config = config  # the public identifiers only (K2a)
        self.settings = settings or loadSettings()  # settings.json and a fork's mySettings.json (SE1)
        self.services = services
        self.log = log
        self.clock = clock
        self.localToday = localToday  # this device's calendar date (16.4c)
        self.model = AppModel()
        self.state = AmbrosiaState(self.settings)
        self.session = None  # usefulShared.signIn.sessionKeeper.SessionKeeper once started
        self.userId = ""
        self.actions: AmbrosiaActions | None = None  # once signed in
        self.startedIn: float | None = None  # seconds from Python starting to the first real screen (main.py)
        self.foodSource = foodSource or OpenFoodFacts(appVersion)
        self.genericFoods = genericFoods or GenericFoods()
        self.shopSource = shopSource or SKaupat(appVersion)  # the phone's fallback for scans (AM13.5)

    def hasCloudSettings(self) -> bool:
        return all(self.config.get(name) for name in ("supabaseUrl", "supabasePublishableKey", "googleWebClientId"))

    def _fail(self, why: str) -> None:
        self.model.failure = why
        self.model.screen = "failed"

    def startActions(self, userId: str) -> None:
        """Signed in: the actions write rows for this account."""
        self.userId = self.state.userId = userId
        self.actions = AmbrosiaActions(self, self.state, userId, self.clock)

    # --- What each mode provides -------------------------------------------------------------

    def rowsByTable(self) -> dict[str, list[dict[str, Any]]] | None:
        """Every row of every table. None before the store is open."""
        raise NotImplementedError

    async def saveRows(self, edits: Sequence[tuple[str, dict[str, Any]]]) -> list[dict[str, Any]]:
        """The RowStore the actions save through: save, then redraw."""
        raise NotImplementedError

    def syncFacts(self) -> SyncFacts:
        raise NotImplementedError

    def syncedToday(self) -> bool:
        """Whether the cloud's rows were fetched today: the bulk check's Apply waits for it (4g)."""
        return True

    def dismissedCheck(self) -> dt.date | None:
        """The check day whose suggestion you tapped Not now on, remembered on each device (4g, like BN1.1)."""
        return None

    def rememberDismissed(self, checkDate: dt.date) -> None:
        """Keeps Not now for that check day on this device."""

    def extraLogFiles(self) -> list[str]:
        return []

    def afterRefresh(self) -> None:
        """Anything a mode adds to the model after the facts are worked out again (its banners)."""

    def onResume(self) -> None:
        """Back on screen."""

    def describeFailure(self, problem: Exception) -> str | None:
        """Plain words for an expected failure (the PC view's refused writes). None: unexpected."""
        return None

    def openBanner(self, banner: str) -> None:
        """A banner tapped. Only the PC view's old-backup banner leads somewhere (its Backup tab)."""

    # --- The facts ---------------------------------------------------------------------------

    def refresh(self) -> None:
        """Works out the facts again and redraws what changed."""
        rows = self.rowsByTable()
        if rows is None:
            return
        self.state.load(rows)
        today = self.localToday()
        self.model.today = self.state.dayView(today, today)
        self._refreshDays()
        monday = mondayOf(today) - dt.timedelta(weeks=self.model.weekOffset)
        self.model.week = self.state.weekView(monday, today)
        self.model.targets = self.state.targetsView(today)
        meal = self.nextMealNow()
        self.model.nextMeal = nextMealText(meal, self.zone) if showsOn(meal, self.clock(), self.zone) else ""
        lastLogs = {}
        for log in sorted(self.state.logs, key=lambda log: log.loggedAt):
            lastLogs[log.foodId] = log
        self.model.recent = tuple(replace(self._found(item), last=lastLogs.get(item.food.foodId))
                                  for item in self.state.yourFoods() if item.lastUsed)[:20]
        if self.model.historyMonth is not None:
            self.model.historyDays = tuple(self.state.historyDays(self.model.historyMonth, today))
        if self.model.historyDay is not None:
            self.model.historyDay = self._dayForHistory(self.model.historyDay.date)
        stored = self.state.foods.get(shakeFoodId(self.userId)) if self.userId else None
        self.model.shakeValues = shakeValues(stored)
        self.model.shakeIsPlaceholder = self.model.shakeValues == placeholder
        if self.model.screen == "copy":
            self.model.copyMeals = self._mealsToCopy()
        self.model.bulkCheck = self.state.bulkCheckView(today, self.dismissedCheck())
        self.model.applyReady = self.syncedToday()
        self.afterRefresh()

    def _refreshDays(self) -> None:
        """The day strip (AM12.1, like Talon's DY1.1): this week's seven days, and the day shown if it isn't today.
        A day that's left the strip (a new week) goes back to today."""
        today = self.localToday()
        monday = mondayOf(today)
        self.model.weekDays = tuple(monday + dt.timedelta(days=offset) for offset in range(7))
        shown = self.model.dayShown
        if shown is not None and (shown == today or shown not in self.model.weekDays):
            shown = self.model.dayShown = None
        self.model.dayView = self.state.dayView(shown, today, ahead=shown > today) if shown is not None else None

    def showDay(self, date: dt.date) -> None:
        """A day in the strip tapped: Today shows it, to look at or edit."""
        self.model.dayShown = date
        self.model.notice = ""
        self._refreshDays()

    def shiftDay(self, step: int) -> None:
        """A swipe on Today: the next day (1) or the one before (-1) in the strip, stopping at its ends."""
        days = self.model.weekDays
        current = self.model.dayShown or self.localToday()
        if current not in days:
            return
        index = min(max(days.index(current) + step, 0), len(days) - 1)
        self.showDay(days[index])

    async def _act(self, work) -> bool:
        """Runs an action. A refused entry shows why, anything unexpected goes to the log. True if it worked."""
        try:
            await work
            return True
        except ActionRefused as refused:
            self.model.notice = str(refused)
        except Exception as problem:
            notice = self.describeFailure(problem)
            if notice is None:
                self.log.crash(problem, "save")
                notice = "That didn't work. Details are on the Problems page."
            self.model.notice = notice
        return False

    def selectTab(self, tab: str) -> None:
        self.model.tab = tab

    def showWeek(self, offset: int) -> None:
        self.model.weekOffset = max(0, offset)
        self.refresh()

    def back(self) -> None:
        """The back arrow: from How much or a label to adding food, from there (or anything else) to the tabs. An
        opened entry goes back to its day."""
        opened = ((self.model.screen == "amount" and self.model.picked is not None and self.model.picked.logId)
                  or (self.model.screen == "shake" and self.model.shake is not None and self.model.shake.logId))
        if opened:
            self.model.picked = self.model.shake = None
            self.model.screen = "history" if self.model.historyDay is not None else "main"
        elif self.model.screen == "shake":
            self.model.shake = None
            self.model.screen = "add"
        elif self.model.screen in ("amount", "label", "copy"):
            self.model.screen = "add"
        elif self.model.screen == "add" and self.model.historyDay is not None:
            self.model.screen = "history"
        else:
            self.model.screen = "main"
        self.model.notice = ""

    # --- Adding food (4a, 4d) ----------------------------------------------------------------

    def openAdd(self, meal: str, date: dt.date | None = None) -> None:
        self.model.addMeal, self.model.addDate = meal, date or self.localToday()
        self.model.addMode = "search" if self.mode == "pc" else self.model.addMode
        self.model.results, self.model.searchWords, self.model.notice = None, "", ""
        self.model.screen = "add"

    def setAddMode(self, mode: str) -> None:
        self.model.addMode = mode

    def typeSearch(self, words: str) -> None:
        self.model.searchWords = words

    def _found(self, item: UsedFood) -> Found:
        times = f"eaten {item.uses} times" if item.uses > 1 else "eaten once" if item.uses else "not eaten yet"
        return Found(item.food, item.food.title, f"{_valuesText(item.food)} · {times}")

    async def search(self, words: str) -> None:
        """Your foods and the generic foods from Fineli at once (offline, AM13.3), each with its Finnish name. Then,
        on the phone, packaged foods (AM5.2)."""
        words = words.strip()
        if not words:
            self.model.results = None
            return
        yours = tuple(self._found(item) for item in searchYourFoods(self.state.yourFoods(), words))
        known = {found.food.fineliId for found in yours if found.food and found.food.fineliId}
        generic = tuple(Found(food, food.name, f"{_valuesText(food)} · {self.genericFoods.finnishName(food.fineliId)}")
                        for food in self.genericFoods.search(words) if food.fineliId not in known)
        phone = self.mode == "phone"
        self.model.results = SearchResults(words, yours, generic, (), "Searching…" if phone else "")
        if not phone:
            return
        try:
            products = await self.foodSource.search(words)
        except FoodSourceError as problem:
            self.model.results = SearchResults(words, yours, generic, (), str(problem))
            return
        packaged = tuple(self._product(product) for product in products if product.name)
        if self.model.results is not None and self.model.results.words == words:  # not replaced by a newer search
            self.model.results = SearchResults(words, yours, generic, packaged, "" if packaged else "Nothing found.")

    def _product(self, product: Product) -> Found:
        title = f"{product.name} · {product.brand}" if product.brand else product.name
        if product.complete:
            return Found(product.asFood(), title, _valuesText(product.asFood()))
        return Found(None, title, "values missing or wrong: type them from the label", product)

    async def scan(self) -> None:
        """The phone's camera (AM5.1: ZXing)."""
        answer = await self.services.scanner.scanOpen()
        if answer.get("status") == "cancelled":
            return
        if answer.get("status") != "ok":
            self.model.notice = "The scanner couldn't start. Type the barcode instead."
            self.log.problem("scan", "The scanner couldn't start.", f"{answer.get('errorType')}: {answer.get('message')}")
            return
        await self.useBarcode(str(answer.get("barcode", "")))

    async def useBarcode(self, text: str) -> None:
        """A scanned or typed barcode: your food if you have it. A weighed pack is found by its item whatever it
        weighs (AM11.1), on the phone in Open Food Facts too (AM13.2). A shop's own code goes straight to typing the
        label (AM5.4). Otherwise Open Food Facts, then on the phone S-kaupat when Open Food Facts doesn't have it
        all (AM13.5), and typing the label when neither does (AM2.3)."""
        try:
            barcode = cleanBarcode(text)
        except ValueError as problem:
            self.model.notice = str(problem)
            return
        weighed = weighedPack(barcode)
        weighedG = None
        if weighed is not None:
            barcode, weighedG = weighed
        yours = self.state.foodWithBarcode(barcode)
        if yours is not None:
            self.pick(yours, weighedG)
            return
        if weighed is not None and self.mode != "phone":  # the PC view can't use the search behind it (AM5.2)
            self.typeLabel("A weighed pack: type it from the label once, per 100 g, and every pack of it is found "
                           "whatever it weighs.", barcode=barcode, weighedG=weighedG)
            return
        if weighed is None and isShopCode(barcode):
            self.typeLabel(f"Barcode {barcode} is a shop's own code: type it from the label once, and the next scan "
                           "finds it.", barcode=barcode)
            return
        self.model.busy = "Looking it up…"
        product, problem = None, None
        shopToo = weighed is None and self.mode == "phone"  # S-kaupat lists no weighed packs (AM13.4)
        try:
            product = await (self.foodSource.lookUp(barcode) if weighed is None
                             else self.foodSource.lookUpWeighed(barcode))
        except FoodSourceError as error:
            problem = error
        try:
            if shopToo and not (product and product.complete):
                fromShop = await self._fromShop(barcode)
                if fromShop is not None and (fromShop.complete or product is None):
                    product, problem = fromShop, None
        finally:
            self.model.busy = ""
        if problem is not None:
            self.model.notice = str(problem)
            return
        if product is None:
            why = (f"Barcode {barcode} isn't in Open Food Facts{' or S-kaupat' if shopToo else ''}. Type it from the "
                   "label once, and the next scan finds it." if weighed is None else "A weighed pack Open Food Facts "
                   "doesn't have: type it from the label once, per 100 g, and every pack of it is found whatever it "
                   "weighs.")
            self.typeLabel(why, barcode=barcode, weighedG=weighedG)
        elif not product.complete:
            self.typeLabel(product.labelWhy, product=product, weighedG=weighedG)
        else:
            self.pick(product.asFood(), weighedG)

    async def _fromShop(self, barcode: str) -> Product | None:
        """S-kaupat's product, or None when it doesn't sell it or can't be asked. A page it changed goes on the
        Problems page, so a scan that quietly stopped finding things can be told apart (AM13.5)."""
        try:
            return await self.shopSource.lookUp(barcode)
        except PageChanged as problem:
            self.log.problem("sKaupat", str(problem))
        except FoodSourceError:
            pass  # no connection: Open Food Facts' answer says what's wrong, if anything
        return None

    def pick(self, food: Food, weighedG: float | None = None) -> None:
        """How much (4a): a serving if the food has one, else 100 g (or ml). A weighed pack's weight only fills in
        when you tap Whole pack (AM11.1). The shake, found among your foods, opens its own screen (AM12.3)."""
        if isShake(food.foodId, self.userId):
            self.openShake()
            return
        portion, count = ("servings", 1.0) if food.servingG else ("grams", 100.0)
        self.model.picked = Picked(food, self.model.addMeal, self.model.addDate or self.localToday(), portion, count,
                                   weighedG or None)
        self.model.notice = ""
        self.model.screen = "amount"

    def pickFound(self, found: Found) -> None:
        if found.food is not None:
            self.pick(found.food)
        elif found.product is not None:
            self.typeLabel(found.product.labelWhy, product=found.product)

    async def again(self, found: Found) -> None:
        """Recent's one tap (4a): the same food and amount as last time, into the meal being added to."""
        last = found.last
        if found.food is None or last is None:
            return
        count = last.portionCount if last.portion != "grams" and last.portionCount else last.grams
        date = self.model.addDate or self.localToday()
        portion = givenAs(last.portion, last.unit, found.food.unit)  # Millilitres again for a drink typed in ml
        work = (self.actions.logShake(date, self.model.addMeal, loggedProtein(last))
                if isShake(found.food.foodId, self.userId) else  # the same flavour again (AM12.3)
                self.actions.logFood(date, self.model.addMeal, found.food, portion, count))
        if await self._act(work):
            self.model.screen = "history" if self.model.historyDay is not None else "main"

    def _mealsToCopy(self) -> tuple[PastMeal, ...]:
        return tuple(mealsToCopy(self.state.logs, self.model.addDate or self.localToday(), self.model.addMeal))

    def openCopy(self) -> None:
        """Copy a meal on the add screen (AM14.2): the last 14 days' meals, to copy into the one being added to."""
        self.model.copyMeals = self._mealsToCopy()
        self.model.notice = ""
        self.model.screen = "copy"

    async def copyMeal(self, past: PastMeal) -> None:
        """A meal tapped in Copy a meal: the same foods and amounts go into the meal and day being added to."""
        date = self.model.addDate or self.localToday()
        if await self._act(self.actions.copyMeal([entry.logId for entry in past.entries], date, self.model.addMeal)):
            self.model.copyMeals = ()
            self.model.screen = "history" if self.model.historyDay is not None else "main"

    async def saveAmount(self, portion: str, count: float, meal: str) -> None:
        """How much's button: logs the food, or for an opened entry saves its new amount and meal (AM12.2)."""
        picked = self.model.picked
        if picked is None or picked.readOnly:
            return
        work = (self.actions.changeLog(picked.logId, meal, portion, count) if picked.logId else
                self.actions.logFood(picked.date, meal, picked.food, portion, count))
        if await self._act(work):
            self.model.picked = None
            self.model.screen = "history" if self.model.historyDay is not None else "main"

    def openLog(self, entry: LoggedFood, editable: bool = True) -> None:
        """Something you logged, tapped in its meal (AM12.2): How much with its amount, meal and values as they were
        logged, to change or delete. A serving or a pack keeps the size it had then, like changeLog."""
        if isShake(entry.foodId, self.userId):
            self.model.shake = ShakeDraft(entry.meal, entry.date, loggedProtein(entry), entry.logId, not editable,
                                          entry)
            self.model.notice = ""
            self.model.screen = "shake"
            return
        stored = self.state.foods.get(entry.foodId)
        unitGrams = entry.grams / entry.portionCount if entry.portion != "grams" and entry.portionCount else None
        servingG = unitGrams if entry.portion == "servings" else stored.servingG if stored else None
        packG = unitGrams if entry.portion == "pack" else stored.packG if stored else None
        unit = stored.unit if stored else entry.unit
        food = Food(entry.foodId, stored.source if stored else "label", entry.name, entry.per100, entry.brand,
                    unit=unit, servingG=servingG, packG=packG)
        count = entry.portionCount if entry.portion != "grams" and entry.portionCount else entry.grams
        self.model.picked = Picked(food, entry.meal, entry.date, givenAs(entry.portion, entry.unit, unit), count, None,
                                   entry.logId, not editable)
        self.model.notice = ""
        self.model.screen = "amount"

    async def deleteOpened(self) -> None:
        """Delete on an opened entry, a shake too: it's gone, and its day shows again."""
        opened = self.model.shake if self.model.screen == "shake" else self.model.picked
        if opened is None or opened.logId is None or opened.readOnly:
            return
        if await self._act(self.actions.deleteLog(opened.logId)):
            self.model.picked = self.model.shake = None
            self.model.screen = "history" if self.model.historyDay is not None else "main"

    # --- The protein shake (AM12.3) ----------------------------------------------------------

    def openShake(self) -> None:
        """The shake on the add screen: for the meal and day being added to, its protein starting as saved."""
        self.model.shake = ShakeDraft(self.model.addMeal, self.model.addDate or self.localToday(),
                                      self.model.shakeValues.proteinG)
        self.model.notice = ""
        self.model.screen = "shake"

    async def saveShakeEntry(self, proteinG: float, meal: str) -> None:
        """Adds the shake with this flavour's protein, or saves an opened one's protein and meal."""
        draft = self.model.shake
        if draft is None or draft.readOnly:
            return
        work = (self.actions.changeShake(draft.logId, meal, proteinG) if draft.logId else
                self.actions.logShake(draft.date, meal, proteinG))
        if await self._act(work):
            self.model.shake = None
            self.model.screen = "history" if self.model.historyDay is not None else "main"

    async def saveShakeValues(self, fields: dict[str, str]) -> bool:
        """Your powder's values a serving, as typed. True once saved. A shake being added starts again from the
        saved protein."""
        try:
            numbers = {key: _number(fields.get(key, ""), True) for key in ("powderG", "kcal", "proteinG", "fatG",
                                                                           "carbsG")}
        except ValueError:
            self.model.notice = "Fill in the powder, kcal, protein, fat and carbs of one shake, each a number."
            return False
        if not await self._act(self.actions.saveShake(ShakeValues(**numbers))):
            return False
        draft = self.model.shake
        if draft is not None and draft.logId is None:
            self.model.shake = replace(draft, proteinG=self.model.shakeValues.proteinG)
        return True

    def typeLabel(self, why: str, barcode: str = "", product: Product | None = None,
                  weighedG: float | None = None) -> None:
        def text(value: float | None) -> str:
            return "" if value is None else f"{value:g}"

        draft = LabelDraft(why, barcode, meal=self.model.addMeal, date=self.model.addDate, weighedG=weighedG)
        if product is not None:
            draft = LabelDraft(why, product.barcode, product.name, product.brand, product.unit, text(product.kcal),
                               text(product.proteinG), text(product.fatG), text(product.carbsG),
                               text(product.servingG), text(product.packG), self.model.addMeal, self.model.addDate,
                               weighedG=weighedG)
        self.model.label, self.model.notice = draft, ""
        self.model.screen = "label"

    async def saveLabel(self, fields: dict[str, str]) -> None:
        """The label's values as typed: per 100 g (or ml), then How much."""
        draft = self.model.label
        if draft is None:
            return
        try:
            numbers = {key: _number(fields.get(key, ""), required) for key, required in
                       (("kcal", True), ("proteinG", True), ("fatG", True), ("carbsG", True),
                        ("servingG", False), ("packG", False))}
        except ValueError as problem:
            self.model.notice = str(problem)
            return
        food = Food("", "label", fields.get("name", "").strip(), Values(numbers["kcal"], numbers["proteinG"],
                                                                      numbers["fatG"], numbers["carbsG"]),
                    fields.get("brand", "").strip(), draft.barcode, unit=fields.get("unit") or draft.unit,
                    servingG=numbers["servingG"], packG=numbers["packG"])
        try:
            saved = await self.actions.saveLabel(food)
        except ActionRefused as refused:
            self.model.notice = str(refused)
            return
        self.model.label = None
        self.pick(saved, draft.weighedG)

    # --- Finishing a meal (AM16) --------------------------------------------------------------

    def nextMealNow(self) -> NextMeal | None:
        """The next meal: the newest finish time plus Between meals from the targets in effect today. None without
        either."""
        gap = self.model.targets.mealGapMin if self.model.targets is not None else None
        return nextMeal(self.state.newestFinish(), gap, self.zone, self.settings.cookAhead, self.settings.quietHours)

    async def finishMeal(self, date: dt.date, meal: str) -> None:
        """Finish meal on one of today's meals: now is its finish time. A card drawn before midnight and tapped after
        it saves nothing, and today's meals show instead."""
        if self._stillToday(date):
            await self._act(self.actions.finishMeal(date, meal))

    async def undoFinish(self, date: dt.date, meal: str) -> None:
        """Undo beside Finished 12:10, on today's meals only (AM16.4)."""
        if self._stillToday(date):
            await self._act(self.actions.undoFinish(date, meal))

    def _stillToday(self, date: dt.date) -> bool:
        if date == self.localToday():
            return True
        self.model.notice = "It's a new day: only today's meals can be finished."
        self.refresh()
        return False

    # --- Water, and changing what's logged ---------------------------------------------------

    async def addWater(self, date: dt.date | None = None) -> None:
        await self._act(self.actions.addWater(date or self.localToday(), waterStepMl))

    async def setWater(self, date: dt.date, ml: int) -> None:
        await self._act(self.actions.setWater(date, ml))

    async def deleteLog(self, logId: str) -> None:
        await self._act(self.actions.deleteLog(logId))

    async def changeLog(self, logId: str, meal: str, portion: str, count: float) -> None:
        await self._act(self.actions.changeLog(logId, meal, portion, count))

    # --- Targets (AM3.1, 4f) -----------------------------------------------------------------

    async def pickTargetsFile(self) -> None:
        files = await self.services.filePicker.pick_files(dialog_title="Pick your targets file", with_data=True,
                                                          file_type=ft.FilePickerFileType.CUSTOM,
                                                          allowed_extensions=["json"])
        if files:
            self.checkTargets(files[0].bytes or b"")

    def checkTargets(self, content: bytes | str) -> None:
        """Reads a targets file and shows it with the current targets next to it, before anything changes."""
        checked: FileCheck = readTargetsFile(content)
        self.model.targetsCheck = checked
        self.model.targetsData = json.loads(content) if checked.targets is not None else None
        self.model.screen = "importTargets"

    async def confirmTargets(self) -> None:
        data = self.model.targetsData
        if data is None or targetsFromJson(data).targets is None:
            return
        if await self._act(self.actions.importTargets(data, self.localToday())):
            self.model.targetsCheck, self.model.targetsData = None, None
            self.model.screen, self.model.tab = "main", "targets"

    # --- History (AM5.5) ---------------------------------------------------------------------

    def openHistory(self) -> None:
        self.model.historyMonth = self.localToday().replace(day=1)
        self.model.historyDay = None
        self.model.screen = "history" if self.mode == "phone" else "main"
        if self.mode == "pc":
            self.model.tab = "history"
        self.refresh()

    def showMonth(self, monthsBack: int) -> None:
        month = self.localToday().replace(day=1)
        for _ in range(max(0, monthsBack)):
            month = (month - dt.timedelta(days=1)).replace(day=1)
        self.model.historyMonth = month
        self.refresh()

    def mealsOffered(self, date: dt.date, keep: str | None = None) -> tuple[str, ...]:
        """The meals How much and the shake offer for a day (AM15.2): no Workout on a rest day, unless the entry
        is already there."""
        return mealsOn(self.state.dayKind(date), keep)

    def _dayForHistory(self, date: dt.date):
        editable = self.mode == "pc" or (self.localToday() - date).days < phoneEditableDays
        return self.state.dayView(date, self.localToday(), editable)

    def editDay(self, date: dt.date) -> None:
        self.model.historyDay = self._dayForHistory(date)

    def closeDay(self) -> None:
        self.model.historyDay = None

    # --- The bulk check's suggestion (4g) ----------------------------------------------------

    async def applySuggestion(self) -> None:
        """Apply: the suggested change from today. It waits until Ambrosia has synced today, so a weigh-in
        logged late in Talon isn't missed."""
        view = self.model.bulkCheck
        if view is None or view.suggestion is None:
            return
        if not self.syncedToday():
            self.model.notice = ("Apply waits until Ambrosia has synced today, so a late weigh-in isn't missed. "
                                 "Check the internet and try again in a minute.")
            return
        if await self._act(self.actions.applyChange(view.check, view.settings, view.importId, self.localToday())):
            change = view.suggestion.kcal
            self.model.notice = f"{'Added' if change > 0 else 'Removed'} {abs(change)} kcal a day from today."

    def dismissSuggestion(self) -> None:
        """Not now: the suggestion goes away on this device, and nothing changes."""
        view = self.model.bulkCheck
        if view is not None and view.check is not None:
            self.rememberDismissed(view.check.checkDate)
            self.refresh()

    async def undoChange(self, checkDate: dt.date) -> None:
        """Undo on Targets: the change is deleted, as if it never happened (4g)."""
        await self._act(self.actions.undoChange(checkDate))

    # --- Problems (12d, DG1.1) ---------------------------------------------------------------

    def openProblems(self) -> None:
        self.model.problems = self.problemsLines()
        self.model.screen = "problems"

    def closeProblems(self) -> None:
        self.model.screen = "main" if self.session is not None and self.session.isSignedIn() else "signIn"

    async def copyProblems(self) -> None:
        await self.services.clipboard.set("\n".join(self.model.problems))
        self.model.notice = "Copied."

    def clearProblems(self) -> None:
        self.log.clear()
        self.model.problems = self.problemsLines()

    def tryRefusedAgain(self) -> None:
        """The phone sends refused changes again. The PC view has none."""

    def problemsLines(self) -> tuple[str, ...]:
        check = self.log.check(self.extraLogFiles())
        recent = tuple((entry.at, entry.area, entry.plainWords, entry.technical) for entry in self.log.entries(limit=20))
        backups = [row for row in self.state.rows.get("dietBackups", {}).values()]
        return problemsReport(f"{appName} {appVersion}", appSchema, self.syncFacts(),
                              LogFacts(check.lines, check.tokenShapedStrings, check.knownSecretsFound, recent),
                              self.clock(), lastBackup=lastBackupText(backups, self.clock()), startedIn=self.startedIn)


def _valuesText(food: Food) -> str:
    values = food.per100
    return (f"{values.kcal:.0f} kcal · P {values.proteinG:g} · F {values.fatG:g} · C {values.carbsG:g} "
            f"per 100 {food.unit}")


def _number(text: str, required: bool) -> float | None:
    text = text.strip().replace(",", ".")
    if not text:
        if required:
            raise ValueError("Fill in kcal, protein, fat and carbs per 100 g, as on the label.")
        return None
    try:
        return float(text)
    except ValueError:
        raise ValueError(f"{text!r} isn't a number.") from None
