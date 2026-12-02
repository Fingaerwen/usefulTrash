"""Foods, amounts and what you ate (Ambrosia plan 4a, 4e, AM2.4, AM2.5)."""

import datetime as dt

import pytest

from ambrosia.rules.barcodes import checkDigitFits, cleanBarcode, isShopCode, weighedPack
from ambrosia.rules.foods import (
    Food,
    FoodProblem,
    LoggedFood,
    Values,
    addsDrinkWater,
    amountText,
    byMeal,
    checkValues,
    dayTotal,
    entryUnit,
    foodRowId,
    givenAs,
    gramsFor,
    mealsToCopy,
    searchYourFoods,
    storedPortion,
    yourFoods,
)
from usefulTestKit import userA, userB

chicken = Food("f1", "usda", "Chicken, breast, boneless, skinless, raw", Values(112, 22.5, 1.9, 0), usdaId=2646170)
skyr = Food("f2", "openFoodFacts", "Skyr Natural", Values(62, 11, 0.2, 4), "Milbona", "4056489012345",
            servingG=150, packG=450)
monday = dt.date(2026, 10, 26)


def at(hour: int, minute: int = 0, day: dt.date = monday) -> dt.datetime:
    return dt.datetime(day.year, day.month, day.day, hour, minute, tzinfo=dt.UTC)


def logged(food: Food, grams: float, meal: str = "lunch", when: dt.datetime | None = None, logId: str = "l1",
           day: dt.date = monday, portion: str = "grams", count: float | None = None) -> LoggedFood:
    return LoggedFood(logId, day, meal, when or at(12), food.foodId, food.name, food.per100, grams, food.brand,
                      food.unit, portion, count)


def testValuesScaleWithTheAmount():
    eaten = chicken.per100.scaled(200)
    assert (eaten.kcal, eaten.proteinG, eaten.fatG, eaten.carbsG) == pytest.approx((224, 45, 3.8, 0))


def testAmountsInGramsServingsOrPartOfThePack():
    assert gramsFor(skyr, "grams", 170) == 170
    assert gramsFor(skyr, "servings", 1) == 150
    assert gramsFor(skyr, "pack", 0.5) == 225
    assert gramsFor(skyr, "servings", 1 / 3) == 50  # rounded to 0.1 g


@pytest.mark.parametrize("portion, count, why", [
    ("servings", 1, "no serving size"), ("pack", 1, "no pack size"), ("grams", 0, "above 0"),
    ("grams", -5, "above 0"), ("grams", float("nan"), "above 0"), ("grams", 20_000, "over 10 kg"),
    ("spoons", 1, "isn't a way"),
])
def testAmountsThatCantBeWorkedOut(portion, count, why):
    with pytest.raises(FoodProblem, match=why):
        gramsFor(chicken, portion, count)


def testAmountsReadAsYouSaidThem():
    assert amountText(200) == "200 g"
    assert amountText(300, "ml") == "300 ml"
    assert amountText(150, portion="servings", count=1) == "1 serving (150 g)"
    assert amountText(300, portion="servings", count=2) == "2 servings (300 g)"
    assert amountText(225, portion="pack", count=0.5) == "half the pack (225 g)"
    assert amountText(1250.5) == "1,250.5 g"


@pytest.mark.parametrize("values, why", [
    (Values(951, 0, 100, 0), "kcal"), (Values(100, 120, 0, 0), "Protein"), (Values(100, 50, 40, 30), "together"),
])
def testImpossibleLabelValuesAreRefused(values, why):
    with pytest.raises(FoodProblem, match=why):
        checkValues(values)
    checkValues(Values(884, 0, 100, 0))  # olive oil is possible
    checkValues(Values(902, 0, 100, 0))  # and USDA's lard


def testFoodIdsComeFromWhatTheFoodIs():
    """The phone and the PC view saving the same food make one row (4e)."""
    assert foodRowId(userA, barcode="4056489012345") == foodRowId(userA, barcode="4056489012345")
    assert foodRowId(userA, barcode="4056489012345") != foodRowId(userB, barcode="4056489012345")
    assert foodRowId(userA, usdaId=2646170) != foodRowId(userA, barcode="2646170")
    assert foodRowId(userA) is None  # a label typed without a barcode: a random ID


def testADayInItsMealsInTheOrderLogged():
    logs = [logged(skyr, 150, "snacks", at(15), "a"), logged(chicken, 200, "lunch", at(13), "b"),
            logged(chicken, 100, "lunch", at(12), "c"), logged(chicken, 50, "lunch", at(12), "d", monday + dt.timedelta(1))]
    meals = byMeal(logs, monday)
    assert [log.logId for log in meals["lunch"]] == ["c", "b"]
    assert [log.logId for log in meals["snacks"]] == ["a"] and meals["breakfast"] == meals["dinner"] == ()
    assert dayTotal(logs, monday).kcal == pytest.approx(112 * 3 + 93)


def testWorkoutIsTheDaysFirstMeal():
    """AM15.1: Workout comes before breakfast, in a day's meals and in Copy a meal's order within a day."""
    logs = [logged(skyr, 150, "breakfast", at(8), "a"), logged(chicken, 100, "workout", at(9), "b")]
    assert list(byMeal(logs, monday)) == ["workout", "breakfast", "lunch", "dinner", "snacks"]
    assert [log.logId for log in byMeal(logs, monday)["workout"]] == ["b"]
    found = mealsToCopy(logs, monday + dt.timedelta(days=1), "lunch")
    assert [meal.meal for meal in found] == ["workout", "breakfast"]


def testRecentIsTheMostRecentlyEatenFirstAndSearchTheMostEaten():
    other = Food("f3", "label", "Protein quark, vanilla", Values(72, 10, 0.2, 7.5))
    logs = [logged(chicken, 200, when=at(12), logId="a"), logged(chicken, 200, when=at(18), logId="b"),
            logged(skyr, 150, when=at(20), logId="c")]
    used = yourFoods([chicken, skyr, other], logs)
    assert [item.food.foodId for item in used] == ["f2", "f1", "f3"]  # skyr last eaten, quark never
    assert [item.uses for item in used] == [1, 2, 0]
    assert [item.food.foodId for item in searchYourFoods(used, "chick bre")] == ["f1"]
    assert [item.food.foodId for item in searchYourFoods(used, "milbona")] == ["f2"]  # the brand counts
    assert searchYourFoods(used, "  ") == []


def testBarcodesAreCheckedByTheirLastDigit():
    assert cleanBarcode(" 3017620422003 ") == "3017620422003"  # Nutella
    assert checkDigitFits("5449000000996") and checkDigitFits("96385074")  # Coca-Cola, an EAN-8
    for text, why in (("301762042200A", "only digits"), ("12345", "8, 12, 13 or 14"),
                      ("3017620422004", "last digit"), ("٣٠١٧٦٢٠٤٢٢٠٠٣", "only digits")):  # Nutella in Arabic digits
        with pytest.raises(ValueError, match=why):
            cleanBarcode(text)


def testShopsOwnCodesAreRecognised():
    """AM5.4: GS1's ranges for codes a shop gives its own items."""
    assert isShopCode("2000000000008")  # Open Food Facts had it as someone's pecorino
    assert isShopCode("0212345678903") and isShopCode("0412345678909")
    assert isShopCode("212345678901") and isShopCode("412345678901")  # UPC-A
    assert isShopCode("20123451") and isShopCode("01234565")  # EAN-8
    assert not isShopCode("3017620422003") and not isShopCode("5449000000996") and not isShopCode("96385074")


def testFinnishWeighedPacksAreFoundByTheirItem():
    """AM11.1: 23 YYYY AA PPPP and the check digit, the weight in grams after 23, tens after 24, hundreds after 25.
    Every pack of an item gives the same code, its weight as 0000 with its own check digit."""
    assert weighedPack("2300004201006") == ("2300004200009", 100)  # e-kassa.fi's example: 0.100 kg
    assert weighedPack("2301234504004") == ("2301234500006", 400)
    assert weighedPack("2301234505230") == ("2301234500006", 523)  # the same item, another pack
    assert weighedPack("2412345611557") == ("2412345600001", 11550)  # 11.55 kg
    assert weighedPack("2512345611554") == ("2512345600008", 115500)  # 115.5 kg
    assert checkDigitFits(weighedPack("2301234505230")[0])
    for other in ("2000000000008", "2212345678904", "3017620422003", "20123451", "212345678901"):
        assert weighedPack(other) is None


def testMealsToCopyNewestFirstWithTheMealYoureAddingToFirstInADay():
    """AM14.2: the last 14 days' meals, the newest day first, and in a day the meal being added to first."""
    tuesday = monday + dt.timedelta(days=1)
    logs = [logged(chicken, 200, "lunch", at(12, day=monday), "a", monday),
            logged(skyr, 150, "breakfast", at(8, day=monday), "b", monday),
            logged(skyr, 300, "breakfast", at(8, day=tuesday), "c", tuesday),
            logged(chicken, 250, "dinner", at(18, day=tuesday), "d", tuesday)]
    found = mealsToCopy(logs, tuesday, "dinner")
    assert [(meal.date, meal.meal) for meal in found] == [(tuesday, "breakfast"), (monday, "breakfast"),
                                                         (monday, "lunch")]  # Tuesday's dinner is the one
    found = mealsToCopy(logs, tuesday + dt.timedelta(days=1), "lunch")
    assert [(meal.date, meal.meal) for meal in found] == [(tuesday, "breakfast"), (tuesday, "dinner"),
                                                         (monday, "lunch"), (monday, "breakfast")]
    assert found[2].values.kcal == pytest.approx(224) and found[2].entries[0].logId == "a"


def testMealsToCopyLooksBack14DaysAndShowsTheSameMealOnce():
    """AM14.2: a breakfast you have every day shows once, the newest. Days after the one you're adding to and more
    than 14 days back aren't in it."""
    day = lambda offset: monday + dt.timedelta(days=offset)
    logs = [logged(skyr, 150, "breakfast", at(8, day=day(n)), f"s{n}", day(n)) for n in range(20)]
    logs.append(logged(skyr, 200, "breakfast", at(8, day=day(2)), "other", day(2)))  # day 2 had more skyr
    found = mealsToCopy(logs, day(10), "lunch")
    assert [(meal.date, len(meal.entries)) for meal in found] == [(day(10), 1), (day(2), 2)]
    assert found[0].entries[0].logId == "s10"
    assert [meal.date for meal in mealsToCopy(logs, day(19), "lunch")] == [day(19)]  # day 2 is 17 days back
    assert mealsToCopy(logs, day(10) - dt.timedelta(days=30), "lunch") == []
    twin = Food("f3", "label", skyr.name, skyr.per100, skyr.brand)  # typed again from the label: looks the same
    logs.append(logged(twin, 150, "lunch", at(12, day=day(9)), "twin", day(9)))
    assert [(meal.date, meal.meal) for meal in mealsToCopy(logs, day(10), "lunch")] == [(day(10), "breakfast"),
                                                                                       (day(2), "breakfast")]


# --- Millilitres and Drinks (AM17) ----------------------------------------------------------------

def testMillilitresOnAFoodPer100GramsCountsOneMlAsOneGram():
    """AM17.1: kept as grams in ml, so the cloud needs nothing new. Anything else keeps the food's own unit."""
    assert gramsFor(chicken, "millilitres", 330) == 330.0
    assert (entryUnit("g", "millilitres"), storedPortion("millilitres")) == ("ml", "grams")
    assert (entryUnit("g", "grams"), entryUnit("ml", "grams"), entryUnit("ml", "servings")) == ("g", "ml", "ml")
    assert storedPortion("servings") == "servings"


def testAnEntryInMlOfAFoodPer100GramsOpensAsMillilitres():
    assert givenAs("grams", "ml", "g") == "millilitres"
    assert givenAs("grams", "ml", "ml") == "grams"  # a food per 100 ml: its own Millilitres
    assert givenAs("grams", "g", "g") == "grams" and givenAs("servings", "ml", "g") == "servings"


def drink(per100: Values, unit: str = "ml", meal: str = "lunch", date: dt.date = monday) -> LoggedFood:
    return LoggedFood("l1", date, meal, dt.datetime(2026, 10, 26, 12, tzinfo=dt.UTC), "f1", "x", per100, 330.0,
                      unit=unit)


def testADrinkIsAnEntryInMlWithAlmostNoProteinOrFat():
    """AM17.2: sodas, energy drinks and coffee add their ml to water, milk doesn't."""
    cola, energy, coffee = Values(42, 0.06, 0), Values(45, 0.4, 0), Values(2, 0.31, 0.08)
    milk, appleJuice = Values(46, 3.0, 1.5), Values(44, 0.16, 0.5)  # Fineli's: 0.5 g fat is too much
    for per100 in (cola, energy, coffee):
        assert addsDrinkWater(drink(per100), monday)
    for per100 in (milk, appleJuice):
        assert not addsDrinkWater(drink(per100), monday)
    assert not addsDrinkWater(drink(cola, unit="g"), monday)  # in grams it's food


def testADrinkAddsNoWaterUnderWorkoutOrBeforeItsFirstDay():
    """AM17.2 like the shake (AM15.3), and AM17.3: from Ambrosia 0.4's release day on, none before it's set."""
    cola = Values(42, 0, 0)
    assert not addsDrinkWater(drink(cola, meal="workout"), monday)
    assert not addsDrinkWater(drink(cola), monday + dt.timedelta(days=1))
    assert addsDrinkWater(drink(cola, date=monday + dt.timedelta(days=1)), monday)
    assert not addsDrinkWater(drink(cola), None)


def testDrinksAddWaterFromTheDayAfterTheRelease():
    """AM17.4: 3 Dec 2026 on, the day after Ambrosia 0.4-alpha came out, so drinks logged on release day add none."""
    from ambrosia.rules.today import drinkWaterFrom

    cola = Values(42, 0, 0)
    assert drinkWaterFrom == dt.date(2026, 12, 3)
    assert not addsDrinkWater(drink(cola, date=dt.date(2026, 12, 2)), drinkWaterFrom)
    assert addsDrinkWater(drink(cola, date=dt.date(2026, 12, 3)), drinkWaterFrom)

