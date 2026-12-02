"""Ambrosia's screens drawn as Flet draws them (tests/screenTestKit.py): every screen in both modes without a
layout Flutter refuses (its grey box) or a character the PC view's font can't write (TS1.1), and the main
paths pressed through."""

import asyncio
import datetime as dt
import json

import pytest
from ambrosiaStandIn import StandInApp
from flet import BaseControl
from screenTestKit import (
    draw,
    find,
    label,
    layoutProblems,
    press,
    redraw,
    type_,
    undrawable,
    useLoop,
    visibleTexts,
    walk,
)

from ambrosia.screens.addFood import AmountScreen
from ambrosia.screens.shake import PowderCard, ShakeScreen
from ambrosia.screens.root import AmbrosiaApp
from usefulTestKit import FakeClock, userA

nutella = {"code": "3017620422003", "product_name": "Nutella", "brands": "Ferrero", "product_quantity": 400,
           "product_quantity_unit": "g", "serving_quantity": 15,
           "nutriments": {"energy-kcal_100g": 539, "proteins_100g": 6.3, "fat_100g": 30.9, "carbohydrates_100g": 57.5}}
targetsFile = {
    "format": "ambrosiaTargets", "version": 1, "name": "Bulk from 26 Oct",
    "trainingDay": {"kcal": 3200, "proteinG": 160, "fatG": 90, "carbsG": 440},
    "restDay": {"kcal": 2900, "proteinG": 160, "fatG": 90, "carbsG": 365}, "waterMl": 3000,
    "bulkCheck": {"firstBlockStart": "2026-10-26", "rateKgPerWeek": {"min": 0.15, "max": 0.35}, "stepKcal": 150,
                  "bigStepKcal": 250, "bigGainKg": 2.0, "minWeighIns": 2, "changeMacro": "carbs",
                  "regularWeeks": 8, "bigMissWeeks": 4},
}


@pytest.fixture
def loop():
    loop = asyncio.new_event_loop()
    useLoop(loop)
    yield loop
    loop.close()


def makeApp(mode="phone"):
    clock = FakeClock(dt.datetime(2026, 10, 26, 11, 0, tzinfo=dt.UTC))
    return StandInApp(userA, clock, lambda: clock().date(), mode, products={"3017620422003": nutella})


def drawn(app):
    root = draw(AmbrosiaApp, app, app.model)
    problems = layoutProblems(root)
    assert not problems, problems
    assert undrawable(root) == set(), undrawable(root)
    return root


def everyScreen(app, loop):
    """Visits each screen and tab, drawing each one."""
    for tab in ("today", "week", "targets") + (("history", "backup") if app.mode == "pc" else ()):
        app.selectTab(tab)
        drawn(app)
    app.selectTab("today")
    app.openAdd("lunch")
    for mode in ("search", "scan", "recent"):
        app.setAddMode(mode)
        drawn(app)
    app.openShake()
    drawn(app)  # the protein shake (AM12.3)
    app.openAdd("lunch")
    app.openCopy()
    drawn(app)  # Copy a meal with nothing to copy yet (AM14.2)
    app.openAdd("lunch")
    loop.run_until_complete(app.search("nutella"))
    drawn(app)
    loop.run_until_complete(app.useBarcode("3017620422003"))
    drawn(app)  # How much
    app.pick(app.model.picked.food, 523)
    drawn(app)  # How much with Whole pack
    app.typeLabel("Type it from the label.", barcode="2000000000008")
    drawn(app)
    app.checkTargets(json.dumps(targetsFile).encode())
    drawn(app)
    app.openHistory()
    drawn(app)
    app.editDay(app.localToday())
    drawn(app)
    app.openProblems()
    drawn(app)


@pytest.mark.parametrize("mode", ["phone", "pc"])
def testEveryScreenDraws(mode, loop):
    everyScreen(makeApp(mode), loop)


def testAddingAFoodThroughTheScreens(loop):
    app = makeApp()
    root = drawn(app)
    press(find(root, "Add to Breakfast", "IconButton"))
    assert app.model.screen == "add" and app.model.addMeal == "breakfast"
    root = drawn(app)
    type_(find(root, "Search foods", "TextField"), "nutella")
    root = drawn(app)
    press(find(root, "Search", "Button"))
    root = drawn(app)
    assert "Nutella · Ferrero" in visibleTexts(root)
    press(find(root, "Add Nutella · Ferrero"))
    root = drawn(app)
    assert app.model.screen == "amount" and "This adds".upper() in visibleTexts(root)
    press(find(root, "Add to Breakfast", "Button"))
    root = drawn(app)
    assert app.model.screen == "main" and "Nutella · Ferrero" in visibleTexts(root)
    assert "EATEN" in visibleTexts(root) and "81 kcal" in visibleTexts(root)  # 15 g of Nutella, no targets yet
    assert "81 kcal · 1 g protein" in visibleTexts(root)  # the meal's own kcal and protein (AM14.1)


def testWorkoutComesBeforeBreakfast(loop):
    """AM15.1: a Workout card above Breakfast, its + adds to it like any meal's, and How much offers it too."""
    app = makeApp()
    root = drawn(app)
    texts = visibleTexts(root)
    assert texts.index("Workout") < texts.index("Breakfast") < texts.index("Lunch")
    press(find(root, "Add to Workout", "IconButton"))
    assert app.model.screen == "add" and app.model.addMeal == "workout"
    root = drawn(app)
    assert "Add to Workout" in visibleTexts(root)
    loop.run_until_complete(app.useBarcode("3017620422003"))
    root = drawn(app)
    assert pillNamed(root, "Workout") is not None
    press(find(root, "Add to Workout", "Button"))
    [log] = [row for row in app.rows["foodLogs"].values() if not row["deleted"]]
    assert log["meal"] == "workout"
    root = drawn(app)
    texts = visibleTexts(root)
    assert texts.index("Workout") < texts.index("Nutella · Ferrero") < texts.index("Breakfast")


def testAShakeUnderWorkoutSaysNoWater(loop):
    """AM15.3: the shake screen shows the 600 ml only for a meal that gets it."""
    app = makeApp()
    app.openAdd("workout")
    app.openShake()
    shake = draw(ShakeScreen, app, app.model)
    assert "P 24 g · F 1.5 g · C 3 g" in visibleTexts(shake)
    press(pillNamed(shake, "Lunch"))
    redraw(shake)
    assert "P 24 g · F 1.5 g · C 3 g · 600 ml water" in visibleTexts(shake)


def testNoWorkoutCardOnARestDay(loop):
    """AM15.2: Sunday is a rest day in the plan, so its Today has no Workout card and How much offers no Workout."""
    clock = FakeClock(dt.datetime(2026, 11, 1, 11, 0, tzinfo=dt.UTC))  # a Sunday
    week = [{"exercises": []}] * 5 + [{"makeUp": ["monday"]}, {"restDay": True}]
    plan = {"id": "11111111-1111-1111-1111-111111111111", "deleted": False, "effectiveDate": dt.date(2026, 10, 1),
            "importedAt": dt.datetime(2026, 10, 1, tzinfo=dt.UTC), "planJson": {"week": week}}
    app = StandInApp(userA, clock, lambda: clock().date(), "phone", products={"3017620422003": nutella},
                     rows={"plans": [plan]})
    root = drawn(app)
    texts = visibleTexts(root)
    assert "Workout" not in texts and "Breakfast" in texts
    app.openAdd("lunch")
    loop.run_until_complete(app.useBarcode("3017620422003"))
    root = drawn(app)
    assert "Workout" not in visibleTexts(root) and pillNamed(root, "Breakfast") is not None


def testWholePackFillsInAWeighedPacksWeight(loop):
    """AM11.1: the amount starts as usual, and Whole pack fills in the weight from the pack's barcode."""
    app = makeApp()
    app.openAdd("dinner")
    loop.run_until_complete(app.useBarcode("2301234505230"))
    loop.run_until_complete(app.saveLabel({"name": "Minced beef", "kcal": "180", "proteinG": "20", "fatG": "11",
                                           "carbsG": "0"}))
    amount = draw(AmountScreen, app, app.model)
    assert "180 kcal" in visibleTexts(amount)  # 100 g to start with
    [wholePack] = [control for control in walk(amount) if type(control).__name__ == "Container"
                   and isinstance(control.content, BaseControl) and label(control.content) == "Whole pack · 523 g"]
    press(wholePack)  # the pill around the words
    redraw(amount)  # the amount is the screen's own state, kept by a redraw
    assert "941 kcal" in visibleTexts(amount)
    press(find(amount, "Add to Dinner", "Button"))
    [log] = [row for row in app.rows["foodLogs"].values() if not row["deleted"]]
    assert log["grams"] == 523


def testWaterAndTheSummaryWithoutTargets(loop):
    app = makeApp()
    root = drawn(app)
    assert "No targets yet: import your targets file on the Targets tab." in visibleTexts(root)
    press(find(root, "+250 ml", "Button"))
    root = drawn(app)
    assert "250 ml" in visibleTexts(root)


def testImportingTargetsThroughTheScreens(loop):
    app = makeApp()
    app.checkTargets(json.dumps(targetsFile).encode())
    root = drawn(app)
    press(find(root, "Import", "Button"))
    root = drawn(app)
    assert app.model.tab == "targets" and "3,200" in visibleTexts(root)
    app.selectTab("today")
    root = drawn(app)
    assert any(text.startswith("of 3,200") for text in visibleTexts(root))


def buttons(root) -> list[str]:
    return [label(control) for control in walk(root) if type(control).__name__ == "Button"]


def tooltips(root) -> list[str]:
    return [control.tooltip for control in walk(root) if isinstance(getattr(control, "tooltip", None), str)]


def testTheDayStripShowsAndEditsTheWeeksOtherDays(loop):
    """AM12.1, like Talon's DY1.1: this week's seven days under the header. A day ahead is looked at and logged
    under its own date, without water. A swipe moves along the strip, stopping at its ends, and today's chip goes
    back."""
    from types import SimpleNamespace

    app = makeApp()  # Monday 26 Oct
    monday = app.localToday()
    root = drawn(app)
    days = [tip for tip in tooltips(root) if tip.startswith("Show ") and tip.split()[1].endswith("day")]
    assert days == ["Show Monday (today)", "Show Tuesday", "Show Wednesday", "Show Thursday", "Show Friday",
                    "Show Saturday", "Show Sunday"]
    press(find(root, "Show Wednesday"))
    root = drawn(app)
    texts = visibleTexts(root)
    assert "Wednesday" in texts and "28 Oct · in 2 days · training day" in texts
    assert "+250 ml" not in buttons(root) and "Set the water you added" not in tooltips(root)  # not drunk yet
    press(find(root, "Add to Dinner", "IconButton"))
    assert app.model.screen == "add" and app.model.addDate == monday + dt.timedelta(days=2)
    loop.run_until_complete(app.useBarcode("3017620422003"))
    press(find(drawn(app), "Add to Dinner", "Button"))
    [log] = [row for row in app.rows["foodLogs"].values() if not row["deleted"]]
    assert log["date"] == monday + dt.timedelta(days=2) and app.model.screen == "main"
    root = drawn(app)
    assert "Nutella · Ferrero" in visibleTexts(root) and app.model.dayShown == monday + dt.timedelta(days=2)
    assert app.model.today.eaten.kcal == 0  # today's untouched

    gesture = next(control for control in walk(root) if type(control).__name__ == "GestureDetector")
    gesture.on_horizontal_drag_end(SimpleNamespace(primary_velocity=-800))  # a flick to the left: the next day
    assert app.model.dayShown == monday + dt.timedelta(days=3)
    gesture.on_horizontal_drag_end(SimpleNamespace(primary_velocity=-100))  # too slow: nothing
    assert app.model.dayShown == monday + dt.timedelta(days=3)
    for _ in range(5):
        app.shiftDay(1)
    assert app.model.dayShown == monday + dt.timedelta(days=6)  # the end of the strip
    press(find(drawn(app), "Show Monday (today)"))
    assert app.model.dayView is None and "Monday 26 Oct · training day" in visibleTexts(drawn(app))
    app.shiftDay(-1)  # Monday is the strip's start
    assert app.model.dayView is None


def testTheDayStripEditsADayEarlierInTheWeek(loop):
    """AM12.1: on Thursday, Monday is in the strip, with its own water."""
    app = makeApp()
    app.clock.now += dt.timedelta(days=3)
    app.refresh()
    monday = app.localToday() - dt.timedelta(days=3)
    press(find(drawn(app), "Show Monday"))
    root = drawn(app)
    assert "26 Oct · 3 days ago · training day" in visibleTexts(root) and "+250 ml" in buttons(root)
    press(find(root, "+250 ml", "Button"))
    assert app.state.water == {monday: 250}


def testANewWeekGoesBackToToday(loop):
    """A day shown last week has left the strip, so Today shows today again."""
    app = makeApp()
    app.showDay(app.localToday() + dt.timedelta(days=6))
    app.clock.now += dt.timedelta(days=7)
    app.refresh()
    assert app.model.dayShown is None and app.model.weekDays[0] == app.localToday()


def pillNamed(root, text: str):
    """The tappable part of a pill (the container around its words)."""
    [found] = [control for control in walk(root) if type(control).__name__ == "Container"
               and isinstance(control.content, BaseControl) and label(control.content) == text
               and control.on_click is not None]
    return found


def logNutella(app, loop, date=None, meal="breakfast"):
    """One serving (15 g) of Nutella, from its barcode."""
    app.openAdd(meal, date)
    loop.run_until_complete(app.useBarcode("3017620422003"))
    loop.run_until_complete(app.saveAmount("servings", 1, meal))


def testOpeningAnEntryChangesItsAmountAndMeal(loop):
    """AM12.2: a tap on something logged opens it with what it adds, the amount and the meal. Save keeps the
    serving's size, and the day shows again."""
    app = makeApp()
    logNutella(app, loop)
    press(find(drawn(app), "Nutella · Ferrero: change or delete"))
    assert app.model.screen == "amount" and app.model.picked.logId is not None
    drawn(app)
    root = draw(AmountScreen, app, app.model)  # the amount is the screen's own state, kept by redrawing it
    texts = visibleTexts(root)
    assert "THIS ENTRY" in texts and "81 kcal" in texts and "Add to Breakfast" not in buttons(root)
    [amount] = [control for control in walk(root) if type(control).__name__ == "TextField"]
    assert amount.label == "Servings" and amount.value == "1"
    type_(amount, "2")
    redraw(root)
    press(pillNamed(root, "Lunch"))
    redraw(root)
    assert "162 kcal" in visibleTexts(root)
    press(find(root, "Save", "Button"))
    [log] = [row for row in app.rows["foodLogs"].values() if not row["deleted"]]
    assert (log["meal"], log["portion"], log["portionCount"], log["grams"]) == ("lunch", "servings", 2, 30)
    assert app.model.screen == "main" and app.model.picked is None


def testDeletingAnOpenedEntry(loop):
    app = makeApp()
    logNutella(app, loop)
    press(find(drawn(app), "Nutella · Ferrero: change or delete"))
    press(find(drawn(app), "Delete", "Button"))
    assert [row["deleted"] for row in app.rows["foodLogs"].values()] == [True] and app.model.screen == "main"


def testBackFromAnOpenedEntryGoesToItsDay(loop):
    """From an opened entry the back arrow leads to the day it's on, Today or History's day, not to adding food."""
    app = makeApp()
    logNutella(app, loop)
    press(find(drawn(app), "Nutella · Ferrero: change or delete"))
    press(find(drawn(app), "Back", "IconButton"))
    assert app.model.screen == "main" and app.model.picked is None
    app.openHistory()
    app.editDay(app.localToday())
    press(find(drawn(app), "Nutella · Ferrero: change or delete"))
    press(find(drawn(app), "Back", "IconButton"))
    assert app.model.screen == "history" and app.model.historyDay is not None


def testADayThePhoneCantEditOpensItsEntriesToLookAtOnly(loop):
    """AM5.5: the phone edits the last 7 days. An older entry opens without Save or Delete, and Save does nothing."""
    app = makeApp()
    old = app.localToday() - dt.timedelta(days=8)
    logNutella(app, loop, old)
    app.openHistory()
    app.showMonth(0)
    app.editDay(old)
    press(find(drawn(app), "Nutella · Ferrero: look at it"))
    root = drawn(app)
    assert "Read only: the phone edits the last 7 days, the PC view edits any day." in visibleTexts(root)
    assert buttons(root) == [] and "81 kcal" in visibleTexts(root)
    loop.run_until_complete(app.saveAmount("servings", 3, "lunch"))
    [log] = list(app.rows["foodLogs"].values())
    assert log["grams"] == 15 and not log["deleted"]


def testAddingAShakeAndSettingThePowderThroughTheScreens(loop):
    """AM12.3: the shake at the top of the add screen, its protein typed for this shake, and the powder's values set
    with the pencil. The protein field starts again from the new value."""
    app = makeApp()
    press(find(drawn(app), "Add to Breakfast", "IconButton"))
    press(find(drawn(app), "Add a protein shake"))
    assert app.model.screen == "shake"
    shake = draw(ShakeScreen, app, app.model)
    assert "These are placeholders: set your powder's values with the pencil. Shakes logged before that keep them." \
        in visibleTexts(shake)

    told = []
    powder = draw(PowderCard, app, app.model, told.append)  # its own state, kept by redrawing it alone
    press(find(powder, "Set your powder's values", "IconButton"))
    redraw(powder)
    for name, value in (("Powder g", "32"), ("kcal", "125"), ("Protein g", "25.5"), ("Fat g", "1.6"),
                        ("Carbs g", "2.9")):
        fields = {control.label: control for control in walk(powder) if type(control).__name__ == "TextField"}
        type_(fields[name], value)
        redraw(powder)
    press(find(powder, "Save the powder", "Button"))
    assert told == [25.5] and not app.model.shakeIsPlaceholder

    shake = draw(ShakeScreen, app, app.model)
    assert "32 g · 125 kcal · P 25.5 g · F 1.6 g · C 2.9 g" in visibleTexts(shake)
    [protein] = [control for control in walk(shake) if type(control).__name__ == "TextField"]
    assert protein.label == "Protein in this shake (g)" and protein.value == "25.5"
    type_(protein, "23")
    redraw(shake)
    assert "P 23 g · F 1.6 g · C 2.9 g · 600 ml water" in visibleTexts(shake)
    press(find(shake, "Add to Breakfast", "Button"))
    assert app.model.screen == "main" and app.model.today.eaten.proteinG == pytest.approx(23, abs=0.01)
    root = drawn(app)
    assert "Protein shake" in visibleTexts(root) and "1 serving (32 g)" in visibleTexts(root)


def testTheWaterEditorOpensInTheCardsOwnRow(loop):
    """It opened in a row below, under the tab bar (the phone check, 2026-10-28). Now the field takes the card's row
    and the focus, so the phone keeps it in view, and the pencil sets only what you added (AM12.4)."""
    from ambrosia.screens.today import WaterCard

    app = makeApp()
    app.openAdd("breakfast")
    app.openShake()
    loop.run_until_complete(app.saveShakeEntry(24, "breakfast"))
    loop.run_until_complete(app.addWater())
    card = draw(WaterCard, app, app.model.today)
    assert "850 ml" in visibleTexts(card) and "600 ml from a shake" in visibleTexts(card)
    press(find(card, "Set the water you added", "IconButton"))
    redraw(card)
    [box] = [control for control in walk(card) if type(control).__name__ == "TextField"]
    assert box.label == "Water you added (ml)" and box.value == "250" and box.autofocus
    [row] = [control for control in walk(card) if type(control).__name__ == "Row" and box in control.controls]
    assert [label(control) for control in row.controls[2:]] == ["Save", "Cancel"]
    assert "Plus 600 ml from a shake, added for you." in visibleTexts(card)
    type_(box, "500")
    redraw(card)
    press(find(card, "Save", "Button"))
    assert app.model.today.waterMl == 1100 and app.state.water[app.localToday()] == 500


def testCopyingAMealThroughTheScreens(loop):
    """AM14.2: + on a meal, Copy a meal, tap yesterday's breakfast, and it's in today's lunch."""
    app = makeApp()
    app.openAdd("breakfast")
    loop.run_until_complete(app.useBarcode("3017620422003"))
    loop.run_until_complete(app.saveAmount("servings", 2, "breakfast"))
    app.clock.advance(days=1)
    app.refresh()
    root = drawn(app)
    press(find(root, "Add to Lunch", "IconButton"))
    root = drawn(app)
    press(find(root, "Copy a meal from another day"))
    root = drawn(app)
    texts = visibleTexts(root)
    assert "Copy into Lunch" in texts and "Yesterday · Breakfast" in texts and "162 kcal · 2 g protein" in texts
    press(find(root, "Copy Yesterday · Breakfast"))
    root = drawn(app)
    assert app.model.screen == "main" and "162 kcal · 2 g protein" in visibleTexts(root)  # today's lunch now


def testACutShowsAsTheCutCheck(loop):
    """AM14.4: a cut file says so before it's imported, and the Targets tab calls it the cut check with its aim."""
    app = makeApp()
    cut = json.loads(json.dumps(targetsFile))
    cut["name"] = "Cut from 26 Oct"
    del cut["bulkCheck"]["bigGainKg"]
    cut["bulkCheck"] |= {"rateKgPerWeek": {"min": -0.7, "max": -0.5}, "bigLossKg": 3.4}
    app.checkTargets(json.dumps(cut).encode())
    assert "Cut check from Monday 26 Oct, aiming at −0.7 to −0.5 kg a week" in visibleTexts(drawn(app))
    loop.run_until_complete(app.confirmTargets())
    app.selectTab("targets")
    texts = visibleTexts(drawn(app))
    assert "CUT CHECK" in texts and "−0.7 to −0.5 kg a week" in texts and "BULK CHECK" not in texts
    for mode in ("phone", "pc"):  # drawn without a grey box or a character the PC view's font lacks
        other = makeApp(mode)
        other.checkTargets(json.dumps(cut).encode())
        drawn(other)
        loop.run_until_complete(other.confirmTargets())
        other.selectTab("targets")
        drawn(other)



def testTheMealGapShowsOnTheTargets(loop):
    """AM16: a file with mealGapMin shows it before the import and on the Targets tab, one without leaves it out."""
    app = makeApp()
    app.checkTargets(json.dumps(targetsFile | {"mealGapMin": 210}).encode())
    texts = visibleTexts(drawn(app))
    assert "Between meals" in texts and "3 h 30 min" in texts
    loop.run_until_complete(app.confirmTargets())
    app.selectTab("targets")
    assert "3 h 30 min" in visibleTexts(drawn(app))
    without = makeApp()
    without.checkTargets(json.dumps(targetsFile).encode())
    assert "Between meals" not in visibleTexts(drawn(without))


def withLunch(loop, mode="phone"):
    """Your targets file with 3 h between meals (AM16) and 30 g of Nutella for lunch, at 11:00 on Monday 26 Oct."""
    app = makeApp(mode)
    app.checkTargets(json.dumps(targetsFile | {"mealGapMin": 180}).encode())
    loop.run_until_complete(app.confirmTargets())
    app.openAdd("lunch")
    loop.run_until_complete(app.useBarcode("3017620422003"))
    loop.run_until_complete(app.saveAmount("grams", 30, "lunch"))
    app.selectTab("today")  # importing the file left the Targets tab showing
    return app


def labels(root) -> list[str]:
    return [label(control) for control in walk(root)]


@pytest.mark.parametrize("mode", ["phone", "pc"])
def testFinishMealUnderTodaysMealsWithFood(loop, mode):
    """AM16.4: Finish meal under lunch, which has food, and under no empty meal. Pressed, lunch says Finished 11:00
    with Undo, and the next meal sits at the top of Today. Undo brings Finish meal back. Phone and PC view alike."""
    app = withLunch(loop, mode)
    texts = visibleTexts(drawn(app))
    assert texts.count("Finish meal") == 1 and not [text for text in texts if text.startswith("Next meal")]
    press(find(drawn(app), "Finish Lunch: now is when you finished it"))
    root = drawn(app)
    texts = visibleTexts(root)
    assert "Finished 11:00" in texts and "Finish meal" not in texts
    assert "Next meal 14:00, cooking reminder 13:00" in texts
    press(find(root, "Undo", "TextButton"))
    texts = visibleTexts(drawn(app))
    assert "Finish meal" in texts and "Finished 11:00" not in texts
    assert not [text for text in texts if text.startswith("Next meal")]


def testOtherDaysShowTheirFinishTimeWithoutButtons(loop):
    """AM16.4: on Tuesday, the strip's Monday and Monday in History say Finished 11:00 under lunch, with no Undo and
    no Finish meal, and the next meal's line is Today's alone."""
    app = withLunch(loop)
    press(find(drawn(app), "Finish Lunch: now is when you finished it"))
    monday = app.localToday()
    app.clock.advance(hours=14)  # Tuesday 01:00
    app.refresh()
    app.showDay(monday)
    root = drawn(app)
    assert "Finished 11:00" in visibleTexts(root)
    assert "Undo" not in labels(root) and "Finish meal" not in visibleTexts(root)
    assert not [text for text in visibleTexts(root) if text.startswith("Next meal")]
    app.openHistory()
    app.editDay(monday)
    root = drawn(app)
    assert "Finished 11:00" in visibleTexts(root) and "Undo" not in labels(root)


def testANightFinishSaysThereIsNoReminder(loop):
    """AM16.5: lunch finished at 20:30 with 3 h between meals has its reminder at 22:30, which is night."""
    app = withLunch(loop)
    app.clock.advance(hours=9, minutes=30)
    press(find(drawn(app), "Finish Lunch: now is when you finished it"))
    assert "Next meal 23:30, no cooking reminder at night" in visibleTexts(drawn(app))



def colaPicked(app, loop):
    """Fineli's average cola, per 100 g, on How much."""
    app.openAdd("lunch")
    loop.run_until_complete(app.search("cola"))
    app.pick(next(found.food for found in app.model.results.generic if found.title == "Soft drink, cola, average"))


def pillTexts(root) -> list[str]:
    return [label(control.content) for control in walk(root) if type(control).__name__ == "Container"
            and isinstance(control.content, BaseControl) and control.on_click is not None]


def testMillilitresNextToGramsWithGlassesCansAndBottles(loop):
    """AM17.1: a food per 100 g gets Millilitres next to Grams, offering 100, 250, 330 and 500 ml."""
    app = makeApp()
    colaPicked(app, loop)
    drawn(app)
    root = draw(AmountScreen, app, app.model)
    assert pillTexts(root)[:7] == ["Grams", "Millilitres", "50 g", "100 g", "150 g", "200 g", "250 g"]
    press(pillNamed(root, "Millilitres"))
    redraw(root)
    [amount] = [control for control in walk(root) if type(control).__name__ == "TextField"]
    assert amount.label == "Millilitres" and amount.value == "100"
    assert pillTexts(root)[:6] == ["Grams", "Millilitres", "100 ml", "250 ml", "330 ml", "500 ml"]
    press(pillNamed(root, "330 ml"))
    redraw(root)
    texts = visibleTexts(root)
    assert "147 kcal" in texts and not any("330 g" in text for text in texts)  # Fineli's 44.5 kcal a 100 g
    press(find(root, "Add to Lunch", "Button"))
    [log] = [row for row in app.rows["foodLogs"].values() if not row["deleted"]]
    assert (log["grams"], log["unit"], log["portion"]) == (330.0, "ml", "grams")


def testAFoodPer100MlUsesTheSameMillilitres(loop):
    """Foods per 100 ml keep Millilitres in place of Grams, now with the same 100 to 500 ml."""
    clock = FakeClock(dt.datetime(2026, 10, 26, 11, 0, tzinfo=dt.UTC))
    juice = {"code": "6408430000012", "product_name": "Appelsiinitäysmehu", "brands": "Valio",
             "product_quantity_unit": "ml",
             "nutriments": {"energy-kcal_100g": 45, "proteins_100g": 0.7, "fat_100g": 0, "carbohydrates_100g": 9.5}}
    app = StandInApp(userA, clock, lambda: clock().date(), "phone", products={"6408430000012": juice})
    app.openAdd("breakfast")
    loop.run_until_complete(app.useBarcode("6408430000012"))
    root = draw(AmountScreen, app, app.model)
    [amount] = [control for control in walk(root) if type(control).__name__ == "TextField"]
    assert amount.label == "Millilitres"
    assert pillTexts(root)[:4] == ["100 ml", "250 ml", "330 ml", "500 ml"] and "Grams" not in pillTexts(root)


def testTheWaterCardSaysWhatTheDrinksAdded(loop):
    """AM17.2: "330 ml from drinks" beside the shake's line, on the card and in the pencil's editor."""
    from ambrosia.screens.today import WaterCard

    app = makeApp()
    app.state.drinksFrom = dt.date(2026, 10, 26)
    app.openAdd("breakfast")
    app.openShake()
    loop.run_until_complete(app.saveShakeEntry(24, "breakfast"))
    colaPicked(app, loop)
    loop.run_until_complete(app.saveAmount("millilitres", 330, "lunch"))
    card = draw(WaterCard, app, app.model.today)
    assert "930 ml" in visibleTexts(card) and "600 ml from a shake · 330 ml from drinks" in visibleTexts(card)
    everyScreen(app, loop)
