"""Talon's settings (SE1): its reminders and whether to read Apple Health, from settings.json next to main.py and a
fork's own mySettings.json (usefulShared.settings).

- workoutShakeReminderAt and workoutShakeReminderText: the workout shake reminder on the days the plan has a session
  (NT1.4). Null switches it off.
- creatineReminderAt: the daily creatine reminder (WD3.8). Null switches it off.
- weighInReminderAt: the weigh-in reminder's time (G9.1, NT1.2). Its day stays Friday, like the banner, the Weight
  tab and Ambrosia's bulk check. Null switches it off.
- appleHealth: whether the iPhone app reads steps and calories from Apple Health, which needs a paid Apple developer
  account to sign it (IP1). Android reads Health Connect either way.
"""

import datetime as dt
from dataclasses import dataclass
from pathlib import Path

from usefulShared.settings import Clock, Switch, Text, readSettings

srcFolder = Path(__file__).resolve().parents[1]  # where main.py and settings.json are, in the repo and the builds

fields = {
    "workoutShakeReminderAt": Clock(canBeOff=True),
    "workoutShakeReminderText": Text(),
    "creatineReminderAt": Clock(canBeOff=True),
    "weighInReminderAt": Clock(canBeOff=True),
    "appleHealth": Switch(),
}


@dataclass(frozen=True, slots=True)
class TalonSettings:
    workoutShakeReminderAt: dt.time | None
    workoutShakeReminderText: str
    creatineReminderAt: dt.time | None
    weighInReminderAt: dt.time | None
    appleHealth: bool


def loadSettings(folder: Path = srcFolder) -> TalonSettings:
    """The settings to use. Raises usefulShared.settings.SettingsError for a file that can't be used (the tests and
    the builds check the repo's files first)."""
    return TalonSettings(**readSettings(folder, fields))
