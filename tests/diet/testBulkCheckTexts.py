"""The bulk check in words (ambrosia/screens/bulkCheck.py, 4g): the banner's rule with its numbers, and the newest
check's outcome on the Targets tab, for each way a check can go."""

import copy
import datetime as dt

from ambrosia.rules.bulkCheck import checkBlock
from ambrosia.rules.targets import targetsFromJson
from ambrosia.screens.bulkCheck import blockLine, checkName, outcomeText, rangeText, ruleText, suggestionTitle
from ambrosia.state import BulkCheckView

example = {
    "format": "ambrosiaTargets", "version": 1, "name": "Bulk from 26 Oct",
    "trainingDay": {"kcal": 3200, "proteinG": 160, "fatG": 90, "carbsG": 440},
    "restDay": {"kcal": 3200, "proteinG": 160, "fatG": 90, "carbsG": 440},
    "bulkCheck": {"firstBlockStart": "2026-10-26", "rateKgPerWeek": {"min": 0.15, "max": 0.35}, "stepKcal": 150,
                  "bigStepKcal": 250, "bigGainKg": 2.0, "minWeighIns": 2, "changeMacro": "carbs",
                  "regularWeeks": 8, "bigMissWeeks": 4},
}
settings = targetsFromJson(copy.deepcopy(example)).targets.bulkCheck
firstMonday = dt.date(2026, 10, 26)


def fridays(startKg: float, kgPerWeek: float, weeks: int = 12) -> dict[dt.date, float]:
    return {firstMonday + dt.timedelta(days=4 + 7 * week): round(startKg + kgPerWeek * week, 2) for week in range(weeks)}


cutData = copy.deepcopy(example)
cutData["bulkCheck"].pop("bigGainKg")
cutData["bulkCheck"].update({"rateKgPerWeek": {"min": -0.7, "max": -0.5}, "bigLossKg": 3.4})
cutSettings = targetsFromJson(cutData).targets.bulkCheck


def view(weights, index, applied=False, dismissed=False, using=settings) -> BulkCheckView:
    check = checkBlock(using, weights, [], index)
    suggestion = None if applied or dismissed else check.chosen
    return BulkCheckView(check, suggestion, applied, check.checkDate + dt.timedelta(days=14), using, "import1")


def testTheRegularChecksSuggestion():
    shown = view(fridays(80.0, 0.05), 4)
    assert suggestionTitle(shown.suggestion) == "Add 150 kcal a day?"
    assert ruleText(shown, shown.suggestion) == "+0.05 kg a week over 8 weeks, below your 0.15 to 0.35 kg a week."
    assert blockLine(shown.check.block) == "21 Dec - 3 Jan: 80.43 kg, 2 weigh-ins"
    assert outcomeText(shown) == "Sun 3 Jan: suggests adding 150 kcal a day."


def testABigMissTooHigh():
    shown = view(fridays(80.0, 0.6), 2)
    assert suggestionTitle(shown.suggestion) == "Remove 250 kcal a day?"
    assert ruleText(shown, shown.suggestion) == "+2.40 kg against 4 weeks earlier: more than 2 kg, a big miss."


def testOutcomesWithoutASuggestion():
    assert outcomeText(view(fridays(80.0, 0.25), 4)) == "Sun 3 Jan: no change (+0.25 kg a week, +1.00 kg in 4 weeks)."
    assert outcomeText(view(fridays(80.0, 0.25), 1)) == (
        "Sun 22 Nov: nothing to compare yet. The first big-miss check is Sun 6 Dec, the first regular one Sun 3 Jan.")
    assert outcomeText(view(fridays(80.0, 0.05), 4, applied=True)) == "Sun 3 Jan: applied."
    assert outcomeText(view(fridays(80.0, 0.05), 4, dismissed=True)) == (
        "Sun 3 Jan: suggests adding 150 kcal a day, you tapped Not now.")
    thin = fridays(80.0, 0.25)
    del thin[firstMonday + dt.timedelta(days=4 + 7 * 8)]
    assert outcomeText(view(thin, 4)) == "Sun 3 Jan: skipped, 1 weigh-in and it needs 2."
    comparedThin = fridays(80.0, 0.25)
    del comparedThin[firstMonday + dt.timedelta(days=4)]
    assert outcomeText(view(comparedThin, 2)) == "Sun 6 Dec: skipped, the block 26 Oct - 8 Nov had 1 weigh-in."


def testACutsWords():
    """AM14.4: the cut check, its range with real minus signs, and its rules as losing faster, slower or gaining."""
    assert (checkName(cutSettings), checkName(settings), checkName(None)) == ("Cut check", "Bulk check", "Bulk check")
    assert (rangeText(cutSettings), rangeText(settings)) == ("−0.7 to −0.5 kg a week", "0.15 to 0.35 kg a week")
    fast = view(fridays(85.0, -0.85), 4, using=cutSettings)
    assert ruleText(fast, fast.suggestion) == (
        "−0.85 kg a week over 8 weeks, losing faster than your −0.7 to −0.5 kg a week.")
    slow = view(fridays(85.0, -0.3), 4, using=cutSettings)
    assert suggestionTitle(slow.suggestion) == "Remove 150 kcal a day?"
    assert ruleText(slow, slow.suggestion) == (
        "−0.30 kg a week over 8 weeks, losing slower than your −0.7 to −0.5 kg a week.")
    gaining = view(fridays(85.0, 0.05), 4, using=cutSettings)
    assert ruleText(gaining, gaining.suggestion) == "+0.20 kg against 4 weeks earlier: higher, on a cut a big miss."
    assert ruleText(gaining, gaining.check.regular) == (
        "+0.05 kg a week over 8 weeks, not losing at all, where your range is −0.7 to −0.5 kg a week.")
    lost = view(fridays(85.0, -0.9), 2, using=cutSettings)
    assert ruleText(lost, lost.suggestion) == "−3.60 kg against 4 weeks earlier: more than 3.4 kg lower, a big miss."
    assert outcomeText(view(fridays(85.0, -0.6), 4, using=cutSettings)) == (
        "Sun 3 Jan: no change (−0.60 kg a week, −2.40 kg in 4 weeks).")

