"""Tests for a fork's iPhone release (tools/iphoneRelease.py, IP3.5): the .ipa's layout, Apple Health signed in only
when it's on, and a SideStore source that matches each .ipa the way SideStore 0.6.4 checks it (bundle ID, version,
build number, size, checksum, permissions)."""

import datetime as dt
import hashlib
import json
import os
import plistlib
import stat
import zipfile

import pytest

import iphoneRelease

talon, ambrosia = iphoneRelease.sourceApps
when = dt.datetime(2026, 12, 6, 18, 30, tzinfo=dt.UTC)
site = "https://someone.github.io/usefulTrash/"
downloads = "https://github.com/someone/usefulTrash/releases/download/iphone-12/"


def fakeArchive(appFolder, bundleId, extra=None):
    """What `flet build ipa` leaves: build/ipa/<name>.xcarchive/Products/Applications/<name>.app."""
    bundle = appFolder / "build" / "ipa" / "Runner.xcarchive" / "Products" / "Applications" / "Runner.app"
    (bundle / "Frameworks" / "App.framework").mkdir(parents=True)
    info = {"CFBundleIdentifier": bundleId, "CFBundleShortVersionString": "0.7", "CFBundleVersion": "12",
            "MinimumOSVersion": "13.0", "CFBundleExecutable": "gymTracker", **(extra or {})}
    (bundle / "Info.plist").write_bytes(plistlib.dumps(info, fmt=plistlib.FMT_BINARY))
    executable = bundle / "gymTracker"
    executable.write_bytes(b"\xcf\xfa\xed\xfe program")
    executable.chmod(0o755)
    (bundle / "Frameworks" / "App.framework" / "App").write_bytes(b"\xcf\xfa\xed\xfe flutter")
    os.symlink("App", bundle / "Frameworks" / "App.framework" / "Current")
    return bundle


def testTheIpaHoldsTheAppInPayloadWithItsPermissionsAndLinks(tmp_path):
    appFolder = tmp_path / "gym"
    fakeArchive(appFolder, talon.bundleId)
    ipa = iphoneRelease.pack(appFolder, tmp_path / "out", sign=False)
    assert ipa.name == "Talon.ipa"
    with zipfile.ZipFile(ipa) as archive:
        entries = {entry.filename: entry for entry in archive.infolist()}
        assert "Payload/Runner.app/Info.plist" in entries
        assert stat.S_IMODE(entries["Payload/Runner.app/gymTracker"].external_attr >> 16) == 0o755
        link = entries["Payload/Runner.app/Frameworks/App.framework/Current"]
        assert stat.S_ISLNK(link.external_attr >> 16) and archive.read(link) == b"App"
        assert all(name.startswith("Payload/") for name in entries)


def testAFileFromBefore1980StillGoesIn(tmp_path):
    bundle = fakeArchive(tmp_path / "gym", talon.bundleId)
    old = bundle / "old.txt"
    old.write_text("from a reproducible build")
    os.utime(old, (0, 0))
    ipa = iphoneRelease.pack(tmp_path / "gym", tmp_path / "out", sign=False)
    with zipfile.ZipFile(ipa) as archive:
        assert archive.getinfo("Payload/Runner.app/old.txt").date_time[0] == 1980


def testTheSourcesPicturesAreOnTheSite():
    for app in iphoneRelease.sourceApps:
        assert (iphoneRelease.repoRoot / "site" / app.image).is_file(), app.image


def testAppleHealthIsSignedInOnlyForTalonWithItOn():
    assert iphoneRelease.entitlements("gym", appleHealth=True) == iphoneRelease.healthKit
    assert iphoneRelease.entitlements("gym", appleHealth=False) == {}
    assert iphoneRelease.entitlements("diet", appleHealth=True) == {}


def testTheSourceMatchesEachIpaAsSideStoreChecksIt(tmp_path):
    camera = "Ambrosia scans the barcodes on food packs with the camera."
    fakeArchive(tmp_path / "gym", talon.bundleId)
    fakeArchive(tmp_path / "diet", ambrosia.bundleId, {"NSCameraUsageDescription": camera})
    ipas = [iphoneRelease.pack(tmp_path / folder, tmp_path / "out", sign=False) for folder in ("diet", "gym")]
    found = iphoneRelease.source(ipas, site, downloads, "someone", appleHealth=False, now=when)
    json.dumps(found)  # it's written as JSON
    assert found["identifier"] == "io.github.someone.usefultrash"
    assert found["sourceURL"] == site + "sidestore.json"
    assert [app["name"] for app in found["apps"]] == ["Talon", "Ambrosia"]  # Talon first, whatever the order given
    talonEntry, ambrosiaEntry = found["apps"]
    assert talonEntry["bundleIdentifier"] == "io.github.fingaerwen.gymtracker"
    version = talonEntry["versions"][0]
    ipa = tmp_path / "out" / "Talon.ipa"
    assert version == {
        "version": "0.7", "buildVersion": "12", "date": "2026-12-06T18:30:00Z",
        "localizedDescription": f"Talon {talon.version}", "downloadURL": downloads + "Talon.ipa",
        "size": ipa.stat().st_size, "sha256": hashlib.sha256(ipa.read_bytes()).hexdigest(), "minOSVersion": "13.0"}
    assert talonEntry["downloadURL"] == version["downloadURL"]
    assert talonEntry["iconURL"] == site + "images/talon.webp"
    assert talonEntry["appPermissions"] == {"entitlements": [], "privacy": {}}
    assert ambrosiaEntry["appPermissions"] == {"entitlements": [], "privacy": {"NSCameraUsageDescription": camera}}
    assert ambrosiaEntry["developerName"] == "someone"


def testTheSourceListsAppleHealthWhenItsOn(tmp_path):
    fakeArchive(tmp_path / "gym", talon.bundleId, {"NSHealthShareUsageDescription": "Steps."})
    ipa = iphoneRelease.pack(tmp_path / "gym", tmp_path / "out", sign=False)
    entry = iphoneRelease.source([ipa], site, downloads, "someone", appleHealth=True, now=when)["apps"][0]
    assert entry["appPermissions"] == {"entitlements": sorted(iphoneRelease.healthKit),
                                       "privacy": {"NSHealthShareUsageDescription": "Steps."}}


def testAnUnknownAppIsRefused(tmp_path):
    fakeArchive(tmp_path / "gym", "com.example.other")
    ipa = iphoneRelease.pack(tmp_path / "gym", tmp_path / "out", sign=False)
    with pytest.raises(iphoneRelease.ReleaseProblem, match="isn't Talon or Ambrosia"):
        iphoneRelease.source([ipa], site, downloads, "someone", appleHealth=False, now=when)


def testEachAppsBundleIdIsTheOneItsBuildUses():
    assert (talon.bundleId, ambrosia.bundleId) == ("io.github.fingaerwen.gymtracker", "io.github.fingaerwen.ambrosia")
    assert talon.version.split("-")[0].replace(".", "").isdigit()  # the iPhone's version is its numeric part
