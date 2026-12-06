"""Ambrosia's settings file (SE1, apps/diet/src/settings.json): your values, exactly as the app had them before they
moved into the file, quiet hours with both ends or none, and a fork's mySettings.json (if there is one) has to be
usable too."""

import dataclasses
import datetime as dt

import pytest

from ambrosia.rules.today import DayWater
from ambrosia.settings import AmbrosiaSettings, checked, loadSettings, srcFolder
from usefulShared.settings import SettingsError

yours = AmbrosiaSettings(shakeWaterMl=600, workoutWaterMl=1300, eveningReminderAt=dt.time(20, 0),
                         cookingReminderAheadMin=60, cookingQuietFrom=dt.time(22, 0), cookingQuietUntil=dt.time(7, 0))


def testYourValues():
    assert (srcFolder / "settings.json").is_file()
    if (srcFolder / "mySettings.json").exists():  # a fork: its own values are its business, but they have to load
        assert isinstance(loadSettings(), AmbrosiaSettings)
        return
    assert loadSettings() == yours
    assert yours.cookAhead == dt.timedelta(hours=1)
    assert yours.quietHours == (dt.time(22, 0), dt.time(7, 0))


def testQuietHoursNeedBothEndsOrNone():
    assert checked(dataclasses.replace(yours, cookingQuietFrom=None, cookingQuietUntil=None)).quietHours is None
    with pytest.raises(SettingsError, match="both times or both null"):
        checked(dataclasses.replace(yours, cookingQuietUntil=None))
    with pytest.raises(SettingsError, match="can't be the same time"):
        checked(dataclasses.replace(yours, cookingQuietUntil=dt.time(22, 0)))


def testNoCookingReminderAhead():
    assert dataclasses.replace(yours, cookingReminderAheadMin=None).cookAhead is None


def testTheWaterAmountsCount():
    assert DayWater(250, 2, True, 330, 600, 1300).totalMl == 250 + 1200 + 1300 + 330
    assert DayWater(0, 2, True, 0, 450, 900).totalMl == 1800
    assert DayWater(250).totalMl == 250  # only what you added: a day ahead, or the card's own fallback
