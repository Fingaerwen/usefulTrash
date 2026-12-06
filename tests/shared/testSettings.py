"""Tests for the settings files (SE1, usefulShared/settings.py): the owner's settings.json with every value, a fork's
mySettings.json with only what it changes, and the strict checks on both."""

import datetime as dt
import json

import pytest

from usefulShared.settings import Clock, SettingsError, Switch, Text, Whole, parseSettings, readSettings

fields = {"shakeAt": Clock(canBeOff=True), "weighInAt": Clock(), "text": Text(maxLength=20), "waterMl": Whole(0, 2000),
          "leadMin": Whole(1, 600, canBeOff=True), "health": Switch()}
owner = {"shakeAt": "04:30", "weighInAt": "07:00", "text": "Shake time.", "waterMl": 600, "leadMin": 60,
         "health": False}


def refused(owner=owner, mine=None) -> str:
    with pytest.raises(SettingsError) as caught:
        parseSettings(owner, mine, fields)
    return str(caught.value)


def testTheOwnersValues():
    assert parseSettings(owner, None, fields) == {"shakeAt": dt.time(4, 30), "weighInAt": dt.time(7),
                                                  "text": "Shake time.", "waterMl": 600, "leadMin": 60,
                                                  "health": False}


def testAForksOwnFileChangesOnlyWhatItHolds():
    chosen = parseSettings(owner, {"shakeAt": None, "waterMl": 450, "health": True}, fields)
    assert chosen["shakeAt"] is None and chosen["waterMl"] == 450 and chosen["health"] is True
    assert chosen["weighInAt"] == dt.time(7) and chosen["text"] == "Shake time."
    assert parseSettings(owner, {}, fields) == parseSettings(owner, None, fields)


def testUnknownNamesAreRefusedWithTheClosestRealOne():
    assert refused({**owner, "shakeAtt": "05:00"}) == ('settings.json: unknown setting "shakeAtt" '
                                                       '(did you mean "shakeAt"?).')
    assert refused(mine={"waterML": 500}) == 'mySettings.json: unknown setting "waterML" (did you mean "waterMl"?).'
    assert refused(mine={"colour": "red"}) == 'mySettings.json: unknown setting "colour".'


def testTheOwnersFileNeedsEverySetting():
    withoutText = {name: value for name, value in owner.items() if name != "text"}
    assert refused(withoutText) == 'settings.json: "text" is missing.'


def testEachKindIsChecked():
    assert refused(mine={"shakeAt": "4:30"}) == ('mySettings.json: "shakeAt" must be a time like "07:00", '
                                                 'or null to switch it off.')
    assert refused(mine={"shakeAt": "24:00"}).startswith('mySettings.json: "shakeAt" must be a time')
    assert refused(mine={"shakeAt": 430}).startswith('mySettings.json: "shakeAt" must be a time')
    assert refused(mine={"weighInAt": None}) == 'mySettings.json: "weighInAt" must be a time like "07:00".'
    assert refused(mine={"text": ""}) == 'mySettings.json: "text" must be one line of text, at most 20 characters.'
    assert refused(mine={"text": "a" * 21}).startswith('mySettings.json: "text" must be one line')
    assert refused(mine={"text": "two\nlines"}).startswith('mySettings.json: "text" must be one line')
    assert refused(mine={"waterMl": 2001}) == 'mySettings.json: "waterMl" must be a whole number from 0 to 2000.'
    assert refused(mine={"waterMl": 450.5}).startswith('mySettings.json: "waterMl" must be a whole number')
    assert refused(mine={"waterMl": True}).startswith('mySettings.json: "waterMl" must be a whole number')
    assert refused(mine={"waterMl": None}).startswith('mySettings.json: "waterMl" must be a whole number')
    assert refused(mine={"leadMin": 0}) == ('mySettings.json: "leadMin" must be a whole number from 1 to 600, '
                                            'or null to switch it off.')
    assert refused(mine={"health": "yes"}) == 'mySettings.json: "health" must be true or false.'
    assert refused({**owner, "waterMl": -1}).startswith('settings.json: "waterMl"')


def testAFileMustHoldOneBlock():
    assert refused(mine=["shakeAt"]) == "mySettings.json must hold one {...} block of settings."


def testReadingTheFiles(tmp_path):
    with pytest.raises(SettingsError, match="settings.json is missing"):
        readSettings(tmp_path, fields)
    (tmp_path / "settings.json").write_text(json.dumps(owner))
    assert readSettings(tmp_path, fields)["waterMl"] == 600
    (tmp_path / "mySettings.json").write_text('{"waterMl": 450}')
    assert readSettings(tmp_path, fields)["waterMl"] == 450
    (tmp_path / "mySettings.json").write_text('{"waterMl": 450,}')
    with pytest.raises(SettingsError, match="mySettings.json isn't valid JSON"):
        readSettings(tmp_path, fields)
