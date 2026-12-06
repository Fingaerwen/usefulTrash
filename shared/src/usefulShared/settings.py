"""Each app's settings file (SE1): its reminders' times and texts and, in Ambrosia, the water that adds itself, as
values a copy of the repo can change without touching the code.

`settings.json` sits next to the app's main.py and holds every value, the owner's. A fork adds `mySettings.json`
beside it with only the values it changes, so syncing the fork with this repo never clashes over one file. Both are
read once at start and checked strictly: an unknown name is refused with the closest real one as a hint, and so is a
value of the wrong kind. An empty time (null) switches that reminder off.

Everything here is pure apart from readSettings, which reads the two files.
"""

import datetime as dt
import difflib
import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

settingsName = "settings.json"  # the owner's values, every one of them
mineName = "mySettings.json"  # a fork's own values, only the ones it changes. Never in the owner's repo


class SettingsError(ValueError):
    """A settings file that can't be used, saying what's wrong in plain words."""


@dataclass(frozen=True, slots=True)
class Clock:
    """A time of day written "HH:MM". With canBeOff, null switches its reminder off."""

    canBeOff: bool = False


@dataclass(frozen=True, slots=True)
class Text:
    """A line of text, as a notification shows it."""

    maxLength: int = 200


@dataclass(frozen=True, slots=True)
class Whole:
    """A whole number from low to high. With canBeOff, null switches it off."""

    low: int
    high: int
    canBeOff: bool = False


@dataclass(frozen=True, slots=True)
class Switch:
    """true or false."""


Field = Clock | Text | Whole | Switch


def clockFrom(text: str) -> dt.time:
    """ "04:30" as a time. Exactly two digits each side, 00:00 to 23:59."""
    if len(text) != 5 or text[2] != ":" or not (text[:2] + text[3:]).isdigit():
        raise ValueError
    return dt.time(int(text[:2]), int(text[3:]))


def parseValue(name: str, value: Any, field: Field) -> Any:
    """One value checked against its field. Raises SettingsError saying what was expected."""
    if value is None and getattr(field, "canBeOff", False):
        return None
    match field:
        case Clock():
            try:
                if not isinstance(value, str):
                    raise ValueError
                return clockFrom(value)
            except ValueError:
                off = ", or null to switch it off" if field.canBeOff else ""
                raise SettingsError(f'"{name}" must be a time like "07:00"{off}.') from None
        case Text():
            if not isinstance(value, str) or not value.strip() or len(value) > field.maxLength or "\n" in value:
                raise SettingsError(f'"{name}" must be one line of text, at most {field.maxLength} characters.')
            return value.strip()
        case Whole():
            if isinstance(value, bool) or not isinstance(value, int) or not field.low <= value <= field.high:
                off = ", or null to switch it off" if field.canBeOff else ""
                raise SettingsError(f'"{name}" must be a whole number from {field.low} to {field.high}{off}.')
            return value
        case Switch():
            if not isinstance(value, bool):
                raise SettingsError(f'"{name}" must be true or false.')
            return value
    raise SettingsError(f'"{name}" has no known kind.')


def _checkNames(values: Mapping[str, Any], fields: Mapping[str, Field], fileName: str) -> None:
    """Every name must be a real setting. A typo gets the closest real one as a hint."""
    for name in values:
        if name not in fields:
            closest = difflib.get_close_matches(name, list(fields), n=1)
            hint = f' (did you mean "{closest[0]}"?)' if closest else ""
            raise SettingsError(f'{fileName}: unknown setting "{name}"{hint}.')


def parseSettings(owner: Mapping[str, Any], mine: Mapping[str, Any] | None,
                  fields: Mapping[str, Field]) -> dict[str, Any]:
    """The values to use: the owner's file, every setting in it, with the fork's own file on top. Each value is
    checked where it's written, so a mistake names the file it's in."""
    for values, fileName in ((owner, settingsName), (mine, mineName)):
        if values is None:
            continue
        if not isinstance(values, Mapping):
            raise SettingsError(f"{fileName} must hold one {{...}} block of settings.")
        _checkNames(values, fields, fileName)
    missing = [name for name in fields if name not in owner]
    if missing:
        raise SettingsError(f'{settingsName}: "{missing[0]}" is missing.')
    chosen: dict[str, Any] = {}
    for name, field in fields.items():
        if mine is not None and name in mine:
            try:
                chosen[name] = parseValue(name, mine[name], field)
            except SettingsError as problem:
                raise SettingsError(f"{mineName}: {problem}") from None
        else:
            try:
                chosen[name] = parseValue(name, owner[name], field)
            except SettingsError as problem:
                raise SettingsError(f"{settingsName}: {problem}") from None
    return chosen


def _readJson(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError as problem:
        raise SettingsError(f"{path.name} isn't valid JSON: {problem}") from None


def readSettings(folder: Path, fields: Mapping[str, Field]) -> dict[str, Any]:
    """Reads settings.json (it must be there) and mySettings.json (if a fork added one) from the app's folder."""
    ownerPath = folder / settingsName
    if not ownerPath.is_file():
        raise SettingsError(f"{settingsName} is missing from {folder.name}.")
    minePath = folder / mineName
    return parseSettings(_readJson(ownerPath), _readJson(minePath) if minePath.is_file() else None, fields)
