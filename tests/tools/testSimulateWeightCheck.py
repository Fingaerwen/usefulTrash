"""The simulation behind the targets brief's numbers (tools/simulateWeightCheck.py, AM10.1, AM14.4): it judges
with the app's own checks, so without any scatter it must say exactly what the rules say."""

import random

import pytest

import simulateWeightCheck as simulation


def testWithoutScatterOnPlanNothingIsEverSuggested():
    rng = random.Random(1)
    bulk = simulation.settingsFor(0.15, 0.35, bigGainKg=2.0)
    cut = simulation.settingsFor(-0.7, -0.5, bigLossKg=3.4)
    assert simulation.simulate(bulk, 0.25, 3, rng, scatter=0).change == 0
    assert simulation.simulate(cut, -0.6, 3, rng, scatter=0).change == 0


def testWithoutScatterAMissIsAlwaysSuggestedTheRightWay():
    rng = random.Random(1)
    cut = simulation.settingsFor(-0.7, -0.5, bigLossKg=3.4)
    stalled = simulation.simulate(cut, 0.0, 2, rng, scatter=0)  # 0.0 over 4 weeks isn't a gain: the regular check
    assert (stalled.remove, stalled.add, stalled.regular, stalled.bigMiss) == (1, 0, 1, 0)
    tooFast = simulation.simulate(cut, -1.0, 2, rng, scatter=0)  # 4 kg in 4 weeks: the big miss too, same way
    assert (tooFast.add, tooFast.regular, tooFast.bigMiss) == (1, 1, 1)
    gaining = simulation.simulate(cut, 0.1, 2, rng, scatter=0)
    assert (gaining.remove, gaining.bigMiss) == (1, 1)
    assert stalled.sundays == 2 * 8  # check Sundays 4 to 11 of 12 blocks, for each run


def testOnlySettingsTheAppTakesAreSimulated():
    with pytest.raises(ValueError, match="bigLossKg"):
        simulation.settingsFor(-0.7, -0.5, bigLossKg=2.8)  # losing 0.7 a week for 4 weeks would be a big miss


def testItRuns(capsys):
    assert simulation.main(["--runs", "2", "--seed", "3"]) == 0
    printed = capsys.readouterr().out
    assert "bulk as now" in printed and "as first written" in printed and "cut: -0.7 to -0.5" in printed
    assert "true -1.0 kg a week: add" in printed
