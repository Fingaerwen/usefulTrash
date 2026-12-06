"""Ambrosia's settings (SE1): the water that adds itself and the reminders, from settings.json next to main.py and a
fork's own mySettings.json (usefulShared.settings).

- shakeWaterMl: the water each protein shake adds, outside Workout (AM12.4, AM15.3).
- workoutWaterMl: the water a finished Talon workout that counts adds (AM12.4).
- eveningReminderAt: the evening reminder of the food left today (AM14.3). Null switches it off.
- cookingReminderAheadMin: how long before the next meal the cooking reminder goes off (AM16). Null switches it off,
  and Today still says the next meal.
- cookingQuietFrom and cookingQuietUntil: no cooking reminder between them, overnight. Both null for none.
"""

import datetime as dt
from dataclasses import dataclass
from pathlib import Path

from usefulShared.settings import Clock, SettingsError, Whole, readSettings

srcFolder = Path(__file__).resolve().parents[1]  # where main.py and settings.json are, in the repo and the builds

fields = {
    "shakeWaterMl": Whole(0, 2000),
    "workoutWaterMl": Whole(0, 5000),
    "eveningReminderAt": Clock(canBeOff=True),
    "cookingReminderAheadMin": Whole(1, 600, canBeOff=True),
    "cookingQuietFrom": Clock(canBeOff=True),
    "cookingQuietUntil": Clock(canBeOff=True),
}


@dataclass(frozen=True, slots=True)
class AmbrosiaSettings:
    shakeWaterMl: int
    workoutWaterMl: int
    eveningReminderAt: dt.time | None
    cookingReminderAheadMin: int | None
    cookingQuietFrom: dt.time | None
    cookingQuietUntil: dt.time | None

    @property
    def cookAhead(self) -> dt.timedelta | None:
        """How long before the next meal the cooking reminder goes off. None: no cooking reminder."""
        return None if self.cookingReminderAheadMin is None else dt.timedelta(minutes=self.cookingReminderAheadMin)

    @property
    def quietHours(self) -> tuple[dt.time, dt.time] | None:
        """From when up to when there's no cooking reminder. None: no quiet hours."""
        return None if self.cookingQuietFrom is None else (self.cookingQuietFrom, self.cookingQuietUntil)


def checked(settings: AmbrosiaSettings) -> AmbrosiaSettings:
    """The rules a single value can't check: quiet hours need both ends, and two different ones."""
    if (settings.cookingQuietFrom is None) != (settings.cookingQuietUntil is None):
        raise SettingsError('"cookingQuietFrom" and "cookingQuietUntil" are both times or both null.')
    if settings.cookingQuietFrom is not None and settings.cookingQuietFrom == settings.cookingQuietUntil:
        raise SettingsError('"cookingQuietFrom" and "cookingQuietUntil" can\'t be the same time.')
    return settings


def loadSettings(folder: Path = srcFolder) -> AmbrosiaSettings:
    """The settings to use. Raises usefulShared.settings.SettingsError for a file that can't be used (the tests and
    the builds check the repo's files first)."""
    return checked(AmbrosiaSettings(**readSettings(folder, fields)))
