"""The version shown in the app, the build's version and Android's versionCode must agree (V3a, 12b)."""

import tomllib
from pathlib import Path

import buildRelease
from gym.model import appVersion

settings = tomllib.loads((Path(__file__).resolve().parents[2] / "apps" / "gym" / "pyproject.toml").read_text())


def testShownVersionMatchesTheBuild():
    assert appVersion == settings["project"]["version"]


def testVersionsLookLike0Point7Or0Point7Point1Alpha():
    """0.6-alpha → 0.7-alpha for a full step, 0.7.1-alpha for small fixes after it (V3a, V3b)."""
    assert buildRelease.versionCode(appVersion) is not None


def testVersionCodeFollowsTheVersion():
    """Android's versionCode must go up each release: the middle number times 100 plus the third (12b, V3b).
    0.6-alpha came out before that with the middle number as its versionCode, so it keeps 6 until 0.7-alpha."""
    versionCode = settings["tool"]["flet"]["build_number"]
    assert versionCode == buildRelease.versionCode(appVersion) or (appVersion, versionCode) == ("0.6-alpha", 6)


def testTheAppIsCalledTalonWithGymTrackersPackage():
    """AM1.4, AM9.6: only the visible name changed, so the update installs over Gym Tracker with your data."""
    assert settings["tool"]["flet"]["product"] == "Talon"
    assert settings["tool"]["flet"]["android"]["bundle_id"] == "io.github.fingaerwen.gymtracker"
    assert settings["tool"]["flet"]["android"]["target_arch"] == ["arm64-v8a"]


def testThePcViewIsBuiltForItsAddressWithoutCdns():
    assert settings["tool"]["flet"]["web"] == {"base_url": "/usefulTrash/talon/", "cdn": False}  # 4c
