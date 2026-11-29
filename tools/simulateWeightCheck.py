"""Simulates Ambrosia's bulk and cut checks (apps/diet/docs/plan.md 4g, AM10.1, AM14.4) on Friday weigh-ins: how
often a check Sunday suggests a change while the weight moves exactly as planned, and how often it suggests the
right change when it doesn't. The numbers in the targets brief (apps/diet/plans/targetsFormat.md) come from here.

Each run is a weigh-in every Friday for 24 weeks on a straight line at the true weekly rate, plus the scatter the
weigh-in protocol gives (one weigh-in is about ±0.4 kg around the trend, taken as one standard deviation), typed to
0.1 kg the way a bathroom scale shows it. One scenario weighs after five sessions a week instead, the protocol as
it was first written. The app's own checkBlock judges every check Sunday where both checks can
run, with no change applied in between, so each Sunday counts on its own (neighbouring ones share weigh-ins).

Usage (from the repo root): .venv/bin/python tools/simulateWeightCheck.py [--runs 20000] [--seed 2026]
"""

import argparse
import datetime as dt
import random
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "apps" / "diet" / "src"))

from ambrosia.rules.bulkCheck import checkBlock  # noqa: E402
from ambrosia.rules.targets import BulkCheckSettings, targetsFromJson  # noqa: E402

firstMonday = dt.date(2026, 10, 26)
scatterKg = 0.4  # one weigh-in around the trend, the protocol's own figure (AM10.1)
blocks = 12  # 24 weeks of Fridays


def settingsFor(rateMin: float, rateMax: float, regularWeeks: int = 8, bigMissWeeks: int = 4,
                bigGainKg: float | None = None, bigLossKg: float | None = None,
                minWeighIns: int = 2) -> BulkCheckSettings:
    """A bulkCheck section read through the app's own file check, so only settings it takes are simulated."""
    section = {"firstBlockStart": firstMonday.isoformat(), "rateKgPerWeek": {"min": rateMin, "max": rateMax},
               "stepKcal": 150, "bigStepKcal": 250, "minWeighIns": minWeighIns, "changeMacro": "carbs",
               "regularWeeks": regularWeeks, "bigMissWeeks": bigMissWeeks}
    section |= {"bigGainKg": bigGainKg} if bigGainKg is not None else {"bigLossKg": bigLossKg}
    day = {"kcal": 3000, "proteinG": 160, "fatG": 80, "carbsG": 410}
    checked = targetsFromJson({"format": "ambrosiaTargets", "version": 1, "name": "Simulated", "trainingDay": day,
                               "restDay": day, "bulkCheck": section})
    if checked.targets is None:
        raise ValueError("; ".join(checked.problems))
    return checked.targets.bulkCheck


@dataclass(frozen=True, slots=True)
class Outcome:
    """Of all the check Sundays simulated, the share where…"""

    sundays: int
    change: float  # a change was suggested at all
    add: float  # the suggestion adds kcal
    remove: float  # the suggestion removes kcal
    regular: float  # the regular check called for a change (whether or not it was the one suggested)
    bigMiss: float  # the big miss did


fridays = (4,)  # days into the week the user weighs in on: Friday (AM8.1)
afterSessions = (0, 1, 2, 3, 4)  # after five sessions a week, Monday to Friday: the protocol as first written


def simulate(settings: BulkCheckSettings, trueRate: float, runs: int, rng: random.Random,
             scatter: float = scatterKg, weighDays: tuple[int, ...] = fridays) -> Outcome:
    """Weigh-ins on a straight line at trueRate kg a week with the scatter, judged by the app's checkBlock."""
    first = settings.regularWeeks // 2  # the first block both checks can look back from
    counts = {"change": 0, "add": 0, "remove": 0, "regular": 0, "bigMiss": 0}
    sundays = 0
    for _ in range(runs):
        weights = {firstMonday + dt.timedelta(days=7 * week + day):
                   round(80 + trueRate * (week + (day - 4) / 7) + rng.gauss(0, scatter), 1)
                   for week in range(2 * blocks) for day in weighDays}
        for index in range(first, blocks):
            result = checkBlock(settings, weights, [], index)
            sundays += 1
            chosen = result.chosen
            counts["change"] += chosen is not None
            counts["add"] += chosen is not None and chosen.kcal > 0
            counts["remove"] += chosen is not None and chosen.kcal < 0
            counts["regular"] += bool(getattr(result.regular, "kcal", 0))
            counts["bigMiss"] += bool(getattr(result.bigMiss, "kcal", 0))
    return Outcome(sundays, *(counts[key] / sundays for key in ("change", "add", "remove", "regular", "bigMiss")))


def shareText(share: float) -> str:
    """0.0466 → "4.7% (1 in 21)", 0 → "0% (never in these runs)"."""
    return "0% (never in these runs)" if share == 0 else f"{share:.1%} (1 in {1 / share:,.0f})"


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=int, default=20_000)
    parser.add_argument("--seed", type=int, default=2026)
    options = parser.parse_args(arguments)
    rng = random.Random(options.seed)
    print(f"{options.runs:,} runs of 24 weeks each, Friday weigh-ins scattering ±{scatterKg} kg, seed {options.seed}")
    print("\nOn plan: how often a check Sunday suggests a change (only noise, so every one is a false alarm)")
    firstSpans = settingsFor(0.15, 0.35, 4, 2, bigGainKg=1.0)
    onPlan = [
        ("bulk as now: 0.15 to 0.35, 8 and 4 weeks, bigGainKg 2", settingsFor(0.15, 0.35, bigGainKg=2.0), 0.25,
         fridays),
        ("bulk, the protocol's first spans: 4 and 2 weeks, bigGainKg 1", firstSpans, 0.25, fridays),
        ("bulk, the protocol as first written: 5 weigh-ins a week, 4 and 2 weeks, bigGainKg 1, at least 8",
         settingsFor(0.15, 0.35, 4, 2, bigGainKg=1.0, minWeighIns=8), 0.25, afterSessions),
        *[(f"cut: -0.7 to -0.5, 8 and 4 weeks, bigLossKg {loss:g}", settingsFor(-0.7, -0.5, bigLossKg=loss), -0.6,
           fridays) for loss in (3.0, 3.4, 4.0)],
    ]
    for name, settings, rate, days in onPlan:
        found = simulate(settings, rate, options.runs, rng, weighDays=days)
        print(f"  {name}, true {rate:+} kg a week: a change {shareText(found.change)}, the regular check "
              f"{shareText(found.regular)}, the big miss {shareText(found.bigMiss)}")
    print("\nOff plan, cut -0.7 to -0.5 with bigLossKg 3.4: how often a check Sunday suggests the right change")
    cut = settingsFor(-0.7, -0.5, bigLossKg=3.4)
    for rate, right in ((-1.0, "add"), (-0.8, "add"), (-0.4, "remove"), (-0.2, "remove"), (0.0, "remove")):
        found = simulate(cut, rate, options.runs, rng)
        wrong = found.remove if right == "add" else found.add
        print(f"  true {rate:+} kg a week: {right} {getattr(found, right):.0%} of check Sundays, "
              f"the wrong way {wrong:.1%}, big miss {found.bigMiss:.0%}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
