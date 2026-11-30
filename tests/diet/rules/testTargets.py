"""The targets file, a day's targets, and training or rest days (Ambrosia plan 4f, AM3.1, AM3.2)."""

import copy
import datetime as dt
import json

import pytest

from ambrosia.rules.targets import (
    AppliedChange,
    DayTargets,
    TargetsImport,
    dayKind,
    importsFromRows,
    macroGrams,
    planWeekFromRow,
    readTargetsFile,
    targetsFromJson,
    targetsOn,
    trainedDays,
)

example = {
    "format": "ambrosiaTargets", "version": 1, "name": "Bulk from 26 Oct",
    "trainingDay": {"kcal": 3200, "proteinG": 160, "fatG": 90, "carbsG": 440},
    "restDay": {"kcal": 2900, "proteinG": 160, "fatG": 90, "carbsG": 365},
    "waterMl": 3000,
    "bulkCheck": {"firstBlockStart": "2026-10-26", "rateKgPerWeek": {"min": 0.15, "max": 0.35}, "stepKcal": 150,
                  "bigStepKcal": 250, "bigGainKg": 2.0, "minWeighIns": 2, "changeMacro": "carbs",
                  "regularWeeks": 8, "bigMissWeeks": 4},
}
moment = dt.datetime(2026, 10, 25, 18, 0, tzinfo=dt.UTC)


def changed(**edits) -> dict:
    data = copy.deepcopy(example)
    for path, value in edits.items():
        where, *keys = path.split("__")
        target = data
        for key in [where, *keys][:-1]:
            target = target[key]
        last = [where, *keys][-1]
        if value is ...:
            target.pop(last, None)
        else:
            target[last] = value
    return data


def testTheExampleFileIsRead():
    checked = readTargetsFile(json.dumps(example))
    assert checked.problems == () and checked.warnings == ()
    targets = checked.targets
    assert targets.trainingDay == DayTargets(3200, 160, 90, 440) and targets.restDay.kcal == 2900
    assert targets.waterMl == 3000
    settings = targets.bulkCheck
    assert settings.firstBlockStart == dt.date(2026, 10, 26) and (settings.rateMinKg, settings.rateMaxKg) == (0.15, 0.35)
    assert (settings.stepKcal, settings.bigStepKcal, settings.bigGainKg) == (150, 250, 2.0)
    assert (settings.minWeighIns, settings.changeMacro) == (2, "carbs")
    assert (settings.regularWeeks, settings.bigMissWeeks) == (8, 4)


def testTheMealGapIsOptional():
    """mealGapMin (AM16): minutes from finishing a meal to the next. Left out, no next meal is shown."""
    assert targetsFromJson(changed(mealGapMin=180)).targets.mealGapMin == 180
    assert targetsFromJson(changed(mealGapMin=...)).targets.mealGapMin is None
    assert targetsFromJson(changed(mealGapMin=30)).targets.mealGapMin == 30
    assert targetsFromJson(changed(mealGapMin=720)).targets.mealGapMin == 720


def testWithoutTheBulkCheckItsOff():
    """A file without the section switches the check off, for a cut, say (4f)."""
    checked = targetsFromJson(changed(bulkCheck=..., waterMl=...))
    assert checked.problems == () and checked.targets.bulkCheck is None and checked.targets.waterMl is None


cutRange = {"min": -0.7, "max": -0.5}


def cutFile(**edits) -> dict:
    """The example as a cut (AM14.4): losing 0.5 to 0.7 kg a week, bigLossKg in place of bigGainKg."""
    cut = {"bulkCheck__rateKgPerWeek": cutRange, "bulkCheck__bigGainKg": ..., "bulkCheck__bigLossKg": 3.4}
    return changed(**(cut | edits))


def testACutFileIsRead():
    """AM14.4: a rate range at or below 0 is a cut, its big miss set by bigLossKg."""
    checked = targetsFromJson(cutFile())
    assert checked.problems == ()
    settings = checked.targets.bulkCheck
    assert settings.cut and (settings.rateMinKg, settings.rateMaxKg) == (-0.7, -0.5)
    assert (settings.bigLossKg, settings.bigGainKg) == (3.4, None)
    assert not targetsFromJson(example).targets.bulkCheck.cut
    edge = targetsFromJson(cutFile(bulkCheck__rateKgPerWeek={"min": -0.5, "max": 0}))  # 0 itself is on a cut's side
    assert edge.problems == () and edge.targets.bulkCheck.cut
    lean = targetsFromJson(changed(bulkCheck__rateKgPerWeek={"min": 0, "max": 0.3}))  # and on a bulk's
    assert lean.problems == () and not lean.targets.bulkCheck.cut


@pytest.mark.parametrize("edits, problem", [
    ({"bulkCheck__rateKgPerWeek": {"min": -0.1, "max": 0.3}}, '"bulkCheck.rateKgPerWeek" can\'t go across 0'),
    ({"bulkCheck__bigLossKg": 3.0}, '"bulkCheck.bigLossKg" is for a cut'),
    ({"bulkCheck__bigGainKg": 1.4}, '"bulkCheck.bigGainKg" must be more than 1.4 kg: gaining at 0.35 kg a week'),
    ({"bulkCheck__bigGainKg": ...}, '"bulkCheck.bigGainKg" must be a number of kg from 0.1 to 5.'),
    ({"bulkCheck__rateKgPerWeek": "fast", "bulkCheck__bigGainKg": ...},
     '"bulkCheck.bigGainKg" (a bulk) or "bulkCheck.bigLossKg" (a cut) is missing'),
])
def testABulksBigMissProblems(edits, problem):
    checked = targetsFromJson(changed(**edits))
    assert checked.targets is None
    assert any(problem in line for line in checked.problems), checked.problems


@pytest.mark.parametrize("edits, problem", [
    ({"bulkCheck__bigLossKg": ...}, '"bulkCheck.bigLossKg" must be a number of kg from 0.1 to 10: on a cut'),
    ({"bulkCheck__bigGainKg": 2.0}, '"bulkCheck.bigGainKg" is for a bulk. On a cut'),
    ({"bulkCheck__bigLossKg": 2.8}, '"bulkCheck.bigLossKg" must be more than 2.8 kg: losing at 0.7 kg a week, the most '
                                    'rateKgPerWeek allows, makes 2.8 kg in bigMissWeeks (4)'),
    ({"bulkCheck__bigLossKg": 12}, '"bulkCheck.bigLossKg" must be a number of kg from 0.1 to 10.'),
    ({"bulkCheck__bigLossKg": "3"}, '"bulkCheck.bigLossKg" must be a number of kg from 0.1 to 10.'),
])
def testACutsBigMissProblems(edits, problem):
    checked = targetsFromJson(cutFile(**edits))
    assert checked.targets is None
    assert any(problem in line for line in checked.problems), checked.problems


def testACutsLimitIsMeasuredAgainstItsOwnSpan():
    """8 weeks at up to 0.7 kg a week is 5.6 kg: 5.6 is refused, 5.7 is taken."""
    assert targetsFromJson(cutFile(bulkCheck__bigMissWeeks=8, bulkCheck__bigLossKg=5.6)).targets is None
    assert targetsFromJson(cutFile(bulkCheck__bigMissWeeks=8, bulkCheck__bigLossKg=5.7)).problems == ()


def testAStoredFileIsReadTheWayItWasImported():
    """A file imported before AM14.4 that today's rules refuse is read the way it was then, a bulk, so your targets
    never vanish at an update. A new import of it is refused, and a file that was never readable stays left out."""
    across = changed(bulkCheck__rateKgPerWeek={"min": -0.1, "max": 0.3})
    cutLike = changed(bulkCheck__rateKgPerWeek=cutRange)  # a cut's range with a bulk's bigGainKg
    tight = changed(bulkCheck__bigGainKg=1.0)  # less than 0.35 a week makes in 4 weeks
    for data in (across, cutLike, tight):
        assert targetsFromJson(data).targets is None
        stored = targetsFromJson(data, stored=True)
        assert stored.problems == () and not stored.targets.bulkCheck.cut
        assert stored.targets.bulkCheck.bigGainKg == data["bulkCheck"]["bigGainKg"]
    rows = [{"id": name, "deleted": False, "importedAt": moment, "effectiveDate": dt.date(2026, 10, 25),
             "targetsJson": data} for name, data in (("across", across), ("cut", cutFile()),
                                                    ("broken", changed(version=9)))]
    assert [found.importId for found in importsFromRows(rows)] == ["across", "cut"]
    assert targetsFromJson(cutFile(bulkCheck__bigGainKg=2.0), stored=True).targets is None  # never readable


@pytest.mark.parametrize("edits, problem", [
    ({"format": "gymPlan"}, '"format" must be "ambrosiaTargets"'),
    ({"version": 2}, '"version" must be 1'),
    ({"name": ""}, '"name" must be a short text'),
    ({"trainingDay": ...}, '"trainingDay" is missing'),
    ({"restDay__kcal": 290.5}, '"restDay.kcal" must be a whole number'),
    ({"restDay__proteinG": 900}, '"restDay.proteinG" must be a whole number from 0 to 500'),
    ({"restDay__sugarG": 5}, '"restDay.sugarG" isn\'t a field there'),
    ({"waterMl": -1}, '"waterMl" must be a whole number'),
    ({"mealGapMin": 29}, '"mealGapMin" must be a whole number of minutes from 30 to 720, or left out.'),
    ({"mealGapMin": 721}, '"mealGapMin" must be a whole number of minutes'),
    ({"mealGapMin": 180.5}, '"mealGapMin" must be a whole number of minutes'),
    ({"mealGapMin": "3 h"}, '"mealGapMin" must be a whole number of minutes'),
    ({"mealGapMin": True}, '"mealGapMin" must be a whole number of minutes'),
    ({"bulkCheck__firstBlockStart": "2026-10-27"}, "must be a Monday"),
    ({"bulkCheck__rateKgPerWeek": {"min": 0.35, "max": 0.15}}, "min below max"),
    ({"bulkCheck__stepKcal": 0}, '"bulkCheck.stepKcal"'),
    ({"bulkCheck__minWeighIns": 20}, '"bulkCheck.minWeighIns"'),
    ({"bulkCheck__changeMacro": "protein"}, '"carbs" or "fat"'),
    ({"bulkCheck__wait": 3}, '"bulkCheck.wait" isn\'t a setting'),
    ({"bulkCheck__regularWeeks": 7}, '"bulkCheck.regularWeeks" must be an even number of weeks from 2 to 16'),
    ({"bulkCheck__regularWeeks": 18}, '"bulkCheck.regularWeeks" must be an even number'),
    ({"bulkCheck__bigMissWeeks": ...}, '"bulkCheck.bigMissWeeks" must be an even number'),
    ({"bulkCheck__bigMissWeeks": 10}, '"bulkCheck.bigMissWeeks" can\'t be more than "bulkCheck.regularWeeks"'),
    ({"extra": True}, '"extra" isn\'t a targets field'),
])
def testEveryProblemIsSaidInPlainWords(edits, problem):
    checked = targetsFromJson(changed(**edits))
    assert checked.targets is None
    assert any(problem in line for line in checked.problems), checked.problems


def testAllProblemsAreListedAtOnce():
    checked = targetsFromJson(changed(version=3, restDay__kcal="lots", bulkCheck__changeMacro="sugar"))
    assert len(checked.problems) == 3


def testNotJsonAtAll():
    assert readTargetsFile(b"\xff\xfe nope").problems == ("This isn't a targets file: it can't be read as JSON.",)
    assert targetsFromJson([1, 2]).targets is None


def testMacrosFarFromTheKcalAreAWarningOnly():
    checked = targetsFromJson(changed(trainingDay__carbsG=200))  # 640 + 810 + 800 = 2,250 of 3,200
    assert checked.targets is not None
    assert checked.warnings == ("trainingDay: protein, fat and carbs add up to 2,250 kcal, more than 10% from its "
                                "3,200 kcal.",)


def testAChangeTakesGramsFromItsMacro():
    assert macroGrams(150, "carbs") == 38 and macroGrams(-150, "carbs") == -38  # 37.5, a half away from zero
    assert macroGrams(250, "fat") == 28 and macroGrams(250, "carbs") == 63


def testADaysTargetsAreTheImportInEffectPlusItsChanges():
    first = TargetsImport("i1", moment, dt.date(2026, 10, 25), targetsFromJson(example).targets)
    later = TargetsImport("i2", moment + dt.timedelta(days=30), dt.date(2026, 11, 24),
                          targetsFromJson(changed(trainingDay__kcal=3400)).targets)
    changes = [AppliedChange("i1", dt.date(2026, 11, 22), 250, "carbs", 63),
               AppliedChange("i1", dt.date(2026, 12, 6), 150, "carbs", 38),
               AppliedChange("i2", dt.date(2026, 12, 20), -150, "carbs", -38)]
    assert targetsOn([first], [], dt.date(2026, 10, 24), "training") is None  # before any import
    assert targetsOn([first], changes, dt.date(2026, 11, 21), "training") == DayTargets(3200, 160, 90, 440)
    assert targetsOn([first], changes, dt.date(2026, 11, 22), "rest") == DayTargets(3150, 160, 90, 428)
    # A newer file replaces the targets, changes included. Only its own changes count on it.
    assert targetsOn([first, later], changes, dt.date(2026, 12, 6), "training") == DayTargets(3400, 160, 90, 440)
    assert targetsOn([first, later], changes, dt.date(2026, 12, 20), "training") == DayTargets(3250, 160, 90, 402)


def planRow(days: list[dict], effective: dt.date = dt.date(2026, 10, 1), importId: str = "p1") -> dict:
    return {"id": importId, "effectiveDate": effective, "importedAt": moment, "planJson": {"week": days}}


workout, rest, flex = {"day": "x", "exercises": []}, {"day": "x", "restDay": True}, {"day": "x", "makeUp": ["monday"]}


def testTrainingAndRestDaysFollowTheGymPlan():
    """AM3.2: fixed sessions are training days, the flex day once you've trained on it, the rest day rests."""
    plans = [planWeekFromRow(planRow([workout] * 5 + [flex, rest]))]
    saturday, sunday = dt.date(2026, 10, 31), dt.date(2026, 11, 1)
    assert dayKind(plans, set(), dt.date(2026, 10, 26)) == "training"  # a Monday, trained or not
    assert dayKind(plans, set(), saturday) == "rest"
    assert dayKind(plans, {saturday}, saturday) == "training"
    assert dayKind(plans, {sunday}, sunday) == "rest"
    assert dayKind([], set(), sunday) == "training"  # no plan Ambrosia can read
    newer = planWeekFromRow(planRow([rest] * 6 + [workout], dt.date(2026, 10, 30), "p2"))
    assert dayKind([*plans, newer], set(), sunday) == "training" and dayKind([*plans, newer], set(), saturday) == "rest"
    assert planWeekFromRow({"id": "p3", "effectiveDate": moment.date(), "importedAt": moment,
                            "planJson": {"cycle": []}}) is None


def testTrainedMeansSomethingDoneInTalon():
    day = dt.date(2026, 10, 26)
    rows = [{"date": day, "sets": [{"reps": 8}], "minutes": None, "skipped": False, "deleted": False},
            {"date": day + dt.timedelta(1), "sets": [], "minutes": None, "skipped": True, "deleted": False},
            {"date": day + dt.timedelta(2), "sets": [], "minutes": 20, "skipped": False, "deleted": False},
            {"date": day + dt.timedelta(3), "sets": [{"reps": 8}], "minutes": None, "skipped": False, "deleted": True},
            {"date": day + dt.timedelta(4), "sets": [], "minutes": None, "skipped": False, "deleted": False}]  # an Undo
    assert trainedDays(rows) == {day, day + dt.timedelta(2)}


def testTheBriefsExamplesAndTheExampleFileAreValid():
    """apps/diet/plans/targetsFormat.md's examples are what the app reads: the bulk's first (exampleTargets.json is
    it), then a cut's (AM14.4)."""
    import re
    from pathlib import Path

    brief = Path(__file__).resolve().parents[3] / "apps" / "diet" / "plans"
    bulk, cut = [json.loads(block) for block in re.findall(r"```json\n(.*?)```", (brief / "targetsFormat.md").read_text(),
                                                            re.S)]
    for example in (bulk, cut):
        assert targetsFromJson(example).problems == () and targetsFromJson(example).warnings == ()
    assert json.loads((brief / "exampleTargets.json").read_text()) == bulk
    assert not targetsFromJson(bulk).targets.bulkCheck.cut and targetsFromJson(cut).targets.bulkCheck.cut
