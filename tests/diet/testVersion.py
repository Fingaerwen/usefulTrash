"""Ambrosia's version shown in the app, the build's version and Android's versionCode must agree (V3a, 12b), and its
build settings name it and place its PC view (AM1.2, 4c)."""

import tomllib
from pathlib import Path

import buildRelease
from ambrosia.model import appName, appVersion

settings = tomllib.loads((Path(__file__).resolve().parents[2] / "apps" / "diet" / "pyproject.toml").read_text())


def testShownVersionMatchesTheBuild():
    assert appVersion == settings["project"]["version"]


def testVersionsLookLike0Point7Or0Point7Point1Alpha():
    """0.4-alpha → 0.5-alpha for a full step, 0.4.1-alpha for small fixes after it (V3a, V3b)."""
    assert buildRelease.versionCode(appVersion) is not None


def testVersionCodeFollowsTheVersion():
    """The middle number times 100 plus the third (12b, V3b), so 0.4-alpha is 400. Up to 0.3-alpha it was the
    middle number alone, which is below, so Android takes 0.4-alpha as the update it is."""
    assert settings["tool"]["flet"]["build_number"] == buildRelease.versionCode(appVersion)


def testTheAppIsCalledAmbrosia():
    assert settings["tool"]["flet"]["product"] == appName == "Ambrosia"
    assert settings["tool"]["flet"]["android"]["bundle_id"] == "io.github.fingaerwen.ambrosia"
    assert settings["tool"]["flet"]["android"]["target_arch"] == ["arm64-v8a"]


def testThePcViewIsBuiltForItsAddressWithoutCdns():
    assert settings["tool"]["flet"]["web"] == {"base_url": "/usefulTrash/ambrosia/", "cdn": False}


def testThePackageGuardIsHappyBeforeABuild():
    """Every package of ours has its local path (CS1.1)."""
    import packageGuard

    assert packageGuard.checkBeforeBuild(Path(__file__).resolve().parents[2] / "apps" / "diet") == []
