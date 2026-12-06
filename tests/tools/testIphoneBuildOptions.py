"""Tests for the iPhone build's Info.plist values (tools/iphoneBuildOptions.py, IP2.5): Google's iOS client ID with
its URL scheme the way Flet reads them, Apple Health's text only for Talon with it on, and a made-up value refused
without being repeated."""

from flet_cli.utils.plist import parse_cli_plist_value

import iphoneBuildOptions

fakeClientId = "123456789012-" + "abc123" + ".apps.googleusercontent.com"


def plistValues(options: list[str]) -> dict:
    """What `flet build` puts into Info.plist from the words, read the way Flet reads them."""
    assert options[0::2] == ["--info-plist"] * (len(options) // 2)
    pairs = [option.split("=", 1) for option in options[1::2]]
    return {key: parse_cli_plist_value(value) for key, value in pairs}


def testGooglesClientIdAndItsUrlSchemeGoIntoInfoPlist():
    values = plistValues(iphoneBuildOptions.buildOptions("diet", fakeClientId, appleHealth=False))
    assert values == {
        "GIDClientID": fakeClientId,
        "CFBundleURLTypes": [{"CFBundleTypeRole": "Editor",
                              "CFBundleURLSchemes": ["com.googleusercontent.apps.123456789012-abc123"]}],
    }


def testAppleHealthsTextOnlyForTalonWithItOn():
    talonOn = plistValues(iphoneBuildOptions.buildOptions("gym", fakeClientId, appleHealth=True))
    assert talonOn["NSHealthShareUsageDescription"] == iphoneBuildOptions.healthText
    assert "NSHealthShareUsageDescription" not in plistValues(
        iphoneBuildOptions.buildOptions("gym", fakeClientId, appleHealth=False))
    assert "NSHealthShareUsageDescription" not in plistValues(
        iphoneBuildOptions.buildOptions("diet", fakeClientId, appleHealth=True))


def testTheHealthTextCanGoIntoInfoPlistAsItIs():
    assert not set("&<>") & set(iphoneBuildOptions.healthText)


def testTheStandInHasGooglesShape():
    assert iphoneBuildOptions.clientIdShape.fullmatch(iphoneBuildOptions.standInClientId)


def testEachAppReadsItsOwnClientId(capsys):
    environment = {"GOOGLE_IOS_CLIENT_ID_TALON": fakeClientId, "GOOGLE_IOS_CLIENT_ID_AMBROSIA": ""}
    assert iphoneBuildOptions.main(["apps/gym"], environment) == 0
    assert f"GIDClientID={fakeClientId}" in capsys.readouterr().out.splitlines()
    assert iphoneBuildOptions.main(["apps/diet"], environment) == 1
    assert "GOOGLE_IOS_CLIENT_ID_AMBROSIA is missing" in capsys.readouterr().err


def testAMadeUpClientIdIsRefusedWithoutRepeatingIt(capsys):
    madeUp = 'x"] }] NSAllowsArbitraryLoads=true'
    assert iphoneBuildOptions.main(["apps/diet"], {"GOOGLE_IOS_CLIENT_ID_AMBROSIA": madeUp}) == 1
    output = capsys.readouterr()
    assert output.out == ""
    assert madeUp not in output.err


def testTheCheckUsesTheStandIn(capsys):
    assert iphoneBuildOptions.main(["apps/gym", "--stand-in"], {}) == 0
    words = capsys.readouterr().out.splitlines()
    assert f"GIDClientID={iphoneBuildOptions.standInClientId}" in words
    assert not any(word.startswith("NSHealthShareUsageDescription=") for word in words)  # off in settings.json


def testAWrongFolderIsRefused(capsys):
    assert iphoneBuildOptions.main(["apps/other", "--stand-in"], {}) == 2
    assert "Usage" in capsys.readouterr().err
