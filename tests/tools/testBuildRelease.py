"""Tests for the release script's own rules (tools/buildRelease.py). The full run needs the signing key."""

import pytest

import buildRelease
import makeSigningKey

talon, ambrosia = buildRelease.apps["talon"], buildRelease.apps["ambrosia"]


def testVersionCodesGoUpWithFullStepsAndSmallFixes():
    """V3b: 0.7-alpha is a full step, 0.7.1-alpha a small fix after it, and each versionCode is above the last."""
    order = ["0.6-alpha", "0.6.1-alpha", "0.7-alpha", "0.7.1-alpha", "0.7.2-alpha", "0.7.10-alpha", "0.8-alpha"]
    codes = [buildRelease.versionCode(version) for version in order]
    assert codes == [600, 601, 700, 701, 702, 710, 800] and codes == sorted(codes)
    for wrong in ("0.7.0-alpha", "0.7", "1.0-alpha", "0.7.1", "0.7.100-alpha", "0.7-beta", "v0.7-alpha"):
        assert buildRelease.versionCode(wrong) is None


def testVersionCodesOfEarlierReleasesFromTheirTags():
    tags = ["gym-v0.1-alpha", "gym-v0.12-alpha", "gym-v0.7.1-alpha", "other-v1", "gym-v1.0", "ambrosia-v0.1-alpha"]
    assert buildRelease.releasedBuildNumbers(tags, "gym-v") == [100, 1200, 701]
    assert buildRelease.releasedBuildNumbers(tags, "ambrosia-v") == [100]


def testATagAlreadyOnThisCommitIsPickedUpFromThere():
    """RL5.1: GitHub makes the tag when you publish the release first, and a run can stop after tagging. Either way
    the tag is on the commit being released, so the script carries on. On another commit, the version is old."""
    tags = ["gym-v0.6-alpha", "gym-v0.7-alpha"]
    assert buildRelease.tagState("gym-v0.7.1-alpha", tags, None, "abc") == "new"
    assert buildRelease.tagState("gym-v0.7-alpha", tags, "abc", "abc") == "alreadyHere"
    assert buildRelease.tagState("gym-v0.7-alpha", tags, "def", "abc") == "elsewhere"


def testTheTagSaysWhichApp():
    """Talon keeps Gym Tracker's gym-v tags (AM1.4). Ambrosia's are its own (4h)."""
    assert (talon.tagPrefix, talon.title, talon.folder.name) == ("gym-v", "Talon", "gym")
    assert (ambrosia.tagPrefix, ambrosia.title, ambrosia.folder.name) == ("ambrosia-v", "Ambrosia", "diet")
    for app in (talon, ambrosia):  # each version as written (V3b). Its versionCode is checked in its own testVersion
        version, _ = buildRelease.versionInfo(app)
        assert buildRelease.versionCode(version) is not None


def testTheCommandLineNamesTheApps():
    assert buildRelease.chosenApps(["ambrosia", "talon", "--buildOnly"]) == [talon, ambrosia]  # the joint release
    assert buildRelease.chosenApps(["ambrosia"]) == [ambrosia]
    for wrong in ([], ["--cloudReady"], ["gym"], ["talon", "talon"]):
        with pytest.raises(buildRelease.ReleaseStopped, match="Name the app"):
            buildRelease.chosenApps(wrong)


def testTheSiteHoldsTheStartPageThePagesAndBothPcViews(tmp_path):
    """4c: the start page as index.html with its images, about, privacy and driveToken.html where Google has them,
    and each PC view in the folder the start page links to."""
    builds = {}
    for name in ("talon", "ambrosia"):
        builds[name] = tmp_path / f"{name}Web"
        builds[name].mkdir()
        (builds[name] / "index.html").write_text(f"<title>{name}</title>")
    site = tmp_path / "site"
    buildRelease.assembleSite(site, builds)
    files = {path.relative_to(site).as_posix() for path in site.rglob("*") if path.is_file()}
    assert {"index.html", "about.html", "privacy.html", "driveToken.html", ".nojekyll", "talon/index.html",
            "ambrosia/index.html", "images/talon.webp", "images/goddess.webp", "images/katana.webp"} <= files
    start = (site / "index.html").read_text()
    assert 'href="talon/"' in start and 'href="ambrosia/"' in start
    assert {talon.sitePath, ambrosia.sitePath} == {"talon", "ambrosia"}


def testFingerprintsAreReadFromKeytoolsListing():
    listing = ("Alias name: upload\nCertificate fingerprints:\n\t SHA1: 0A:1B:2C:3D\n"
               "\t SHA256: AA:BB:CC:DD:EE\nSignature algorithm name: SHA384withRSA\n")
    assert makeSigningKey.fingerprints(listing) == {"SHA1": "0A:1B:2C:3D", "SHA256": "AA:BB:CC:DD:EE"}


def testTheSigningFolderIsOutsideTheRepo():
    assert buildRelease.repoRoot not in buildRelease.signingEnvPath.parents
    assert makeSigningKey.signingFolder == buildRelease.signingEnvPath.parent
