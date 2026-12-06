"""Talon's settings file (SE1, apps/gym/src/settings.json): your values, exactly as the app had them before they
moved into the file, and a fork's mySettings.json (if there is one) has to be usable too."""

import datetime as dt

from gym.settings import TalonSettings, loadSettings, srcFolder

yours = TalonSettings(
    workoutShakeReminderAt=dt.time(4, 30),
    workoutShakeReminderText=("Workout shake: 45 g protein, 40 g malto, 1 tbsp creatine, 1 caffeine tablet, "
                              "600 ml water."),
    creatineReminderAt=dt.time(8, 0),
    weighInReminderAt=dt.time(7, 0),
    appleHealth=False,
)


def testYourValues():
    assert (srcFolder / "settings.json").is_file()
    if (srcFolder / "mySettings.json").exists():  # a fork: its own values are its business, but they have to load
        assert isinstance(loadSettings(), TalonSettings)
        return
    assert loadSettings() == yours
