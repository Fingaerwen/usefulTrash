"""The iPhone apps a fork publishes (IP3.5), as the iphone workflow makes them on GitHub:

- pack: the app from `flet build ipa`'s archive, ad-hoc signed (no certificate, no secret) with its permissions, and
  packed as <Title>.ipa, the file SideStore installs. Only Talon with `appleHealth` on has a permission to sign in,
  Apple Health. SideStore reads the permissions from the signature when it signs the app again on the phone.
- source: the SideStore source for the website, sidestore.json, read from the .ipa files themselves. SideStore refuses
  an app whose bundle ID, version, build number or size isn't the source's, so they always come from the app it
  downloads, with each app's permissions and its checksum.

The iPhone check on your repo packs both apps and writes a source too, with stand-in addresses, so this is tried on
every run, but nothing is published there.

Usage (from the repo root):
  python3 tools/iphoneRelease.py pack apps/gym <folder>
  python3 tools/iphoneRelease.py source <site address> <release download address> <developer> <ipa>...
"""

import datetime as dt
import hashlib
import io
import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

repoRoot = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(repoRoot / "apps/gym/src"), str(repoRoot / "shared/src")]

from gym.settings import loadSettings  # noqa: E402

healthKit = {"com.apple.developer.healthkit": True, "com.apple.developer.healthkit.access": []}


@dataclass(frozen=True, slots=True)
class SourceApp:
    """One app as the source shows it. The words are the start page's (site/start.html)."""

    folder: str  # "gym" or "diet", in apps/
    title: str
    subtitle: str
    image: str  # on the site, the start page's art until the apps have icons of their own
    tint: str

    @property
    def project(self) -> dict[str, Any]:
        return tomllib.loads((repoRoot / "apps" / self.folder / "pyproject.toml").read_text(encoding="utf-8"))

    @property
    def bundleId(self) -> str:
        return self.project["tool"]["flet"]["ios"]["bundle_id"]

    @property
    def version(self) -> str:
        return self.project["project"]["version"]  # 0.7-alpha, where the iPhone's own says 0.7


sourceApps = (
    SourceApp("gym", "Talon", "Your gym plan, today's workout, progress and weigh-ins.", "images/talon.webp", "FF2633"),
    SourceApp("diet", "Ambrosia", "What you eat against your targets, with the bulk check on your weight.",
              "images/goddess.webp", "FFB0DA"),
)


class ReleaseProblem(Exception):
    """Something the release can't go on without, in plain words."""


def sourceApp(folder: str) -> SourceApp:
    for app in sourceApps:
        if app.folder == folder:
            return app
    raise ReleaseProblem(f"No app in apps/{folder}: it's apps/gym or apps/diet.")


def entitlements(folder: str, appleHealth: bool) -> dict[str, Any]:
    """The permissions the app is signed with: Apple Health only for Talon with it switched on (IP1.7)."""
    return dict(healthKit) if folder == "gym" and appleHealth else {}


def archivedApp(appFolder: Path) -> Path:
    """The app inside the archive `flet build ipa` made."""
    found = sorted(appFolder.glob("build/ipa/*.xcarchive/Products/Applications/*.app"))
    if len(found) != 1:
        raise ReleaseProblem(f"Expected one app in {appFolder.name}'s archive, found {len(found)}.")
    return found[0]


def adHocSign(bundle: Path, permissions: dict[str, Any]) -> None:
    """Signs with no identity at all ("-"), the way Apple's own tools sign for a test: the frameworks and libraries
    inside first, deepest first, then the app with its permissions. SideStore replaces the signature on the phone."""
    nested = [path for path in bundle.rglob("*") if path.suffix in (".framework", ".dylib")]
    for path in sorted(nested, key=lambda item: len(item.parts), reverse=True):
        subprocess.run(["codesign", "--force", "--sign", "-", "--timestamp=none", str(path)], check=True)
    with tempfile.TemporaryDirectory() as folder:
        permissionsFile = Path(folder) / "entitlements.plist"
        permissionsFile.write_bytes(plistlib.dumps(permissions))
        subprocess.run(["codesign", "--force", "--sign", "-", "--timestamp=none", "--entitlements",
                        str(permissionsFile), str(bundle)], check=True)
    subprocess.run(["codesign", "--verify", "--deep", "--strict", str(bundle)], check=True)


def zipPayload(root: Path, ipa: Path) -> None:
    """Zips root's Payload folder as an .ipa, with each file's permissions and any links kept as they are. A file
    dated before 1980, which zip can't hold, gets 1980 instead of stopping the release."""
    with zipfile.ZipFile(ipa, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as archive:
        for path in sorted((root / "Payload").rglob("*")):
            name = path.relative_to(root).as_posix()
            if path.is_symlink():
                entry = zipfile.ZipInfo(name)
                entry.external_attr = (0o120755 << 16)
                archive.writestr(entry, os.readlink(path))
            elif path.is_dir():
                archive.write(path, name + "/")
            else:
                archive.write(path, name)


def pack(appFolder: Path, outFolder: Path, sign: bool = True) -> Path:
    """<Title>.ipa in outFolder, from the app in the archive."""
    app = sourceApp(appFolder.name)
    archived = archivedApp(appFolder)
    outFolder.mkdir(parents=True, exist_ok=True)
    ipa = outFolder / f"{app.title}.ipa"
    with tempfile.TemporaryDirectory() as folder:
        bundle = Path(folder) / "Payload" / archived.name
        shutil.copytree(archived, bundle, symlinks=True)
        if sign:
            adHocSign(bundle, entitlements(app.folder, loadSettings().appleHealth))
        zipPayload(Path(folder), ipa)
    return ipa


def appInfo(ipa: Path) -> dict[str, Any]:
    """The app's Info.plist, from inside the .ipa."""
    with zipfile.ZipFile(ipa) as archive:
        names = [name for name in archive.namelist()
                 if name.startswith("Payload/") and name.count("/") == 2 and name.endswith(".app/Info.plist")]
        if len(names) != 1:
            raise ReleaseProblem(f"{ipa.name} has no app inside Payload/.")
        return plistlib.load(io.BytesIO(archive.read(names[0])))


def fileDigest(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as content:
        for block in iter(lambda: content.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def sourceIdentifier(siteAddress: str) -> str:
    """io.github.<owner>.<repo>, from the site's address."""
    address = urlparse(siteAddress)
    parts = list(reversed(address.hostname.split("."))) + [part for part in address.path.split("/") if part]
    return ".".join(parts).lower()


def sourceEntry(ipa: Path, siteAddress: str, downloadAddress: str, developer: str, appleHealth: bool,
                now: dt.datetime) -> dict[str, Any]:
    """One app in the source, read from its .ipa."""
    info = appInfo(ipa)
    app = next((each for each in sourceApps if each.bundleId == info.get("CFBundleIdentifier")), None)
    if app is None:
        raise ReleaseProblem(f"{ipa.name} isn't Talon or Ambrosia (its bundle ID is {info.get('CFBundleIdentifier')}).")
    downloadURL = downloadAddress + ipa.name
    version = {
        "version": str(info["CFBundleShortVersionString"]),
        "buildVersion": str(info["CFBundleVersion"]),
        "date": now.astimezone(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "localizedDescription": f"{app.title} {app.version}",
        "downloadURL": downloadURL,
        "size": ipa.stat().st_size,
        "sha256": fileDigest(ipa),
        "minOSVersion": str(info.get("MinimumOSVersion", "13.0")),
    }
    privacy = {key: str(value) for key, value in sorted(info.items()) if "UsageDescription" in key}
    return {
        "name": app.title,
        "bundleIdentifier": app.bundleId,
        "developerName": developer,
        "subtitle": app.subtitle,
        "localizedDescription": app.subtitle,
        "iconURL": siteAddress + app.image,
        "tintColor": app.tint,
        "downloadURL": downloadURL,
        "versions": [version],
        "appPermissions": {"entitlements": sorted(entitlements(app.folder, appleHealth)), "privacy": privacy},
    }


def source(ipas: Iterable[Path], siteAddress: str, downloadAddress: str, developer: str, appleHealth: bool,
           now: dt.datetime) -> dict[str, Any]:
    """The whole SideStore source, its apps in Talon, Ambrosia order."""
    entries = [sourceEntry(ipa, siteAddress, downloadAddress, developer, appleHealth, now) for ipa in ipas]
    order = [app.title for app in sourceApps]
    entries.sort(key=lambda entry: order.index(entry["name"]))
    return {
        "name": "usefulTrash",
        "identifier": sourceIdentifier(siteAddress),
        "subtitle": "Talon and Ambrosia for the iPhone",
        "description": "Talon and Ambrosia, built on GitHub from this copy of usefulTrash. SideStore signs them on "
                       "your phone.",
        "website": siteAddress,
        "sourceURL": siteAddress + "sidestore.json",
        "iconURL": siteAddress + sourceApps[0].image,
        "tintColor": sourceApps[0].tint,
        "apps": entries,
        "news": [],
    }


def main(arguments: list[str]) -> int:
    try:
        if len(arguments) == 3 and arguments[0] == "pack":
            ipa = pack(repoRoot / arguments[1], Path(arguments[2]).resolve())
            print(f"✅ {ipa.name}: {ipa.stat().st_size:,} bytes")
            return 0
        if len(arguments) >= 5 and arguments[0] == "source":
            siteAddress, downloadAddress, developer = arguments[1:4]
            found = source([Path(path) for path in arguments[4:]], siteAddress, downloadAddress, developer,
                           loadSettings().appleHealth, dt.datetime.now(dt.UTC))
            print(json.dumps(found, indent=2))  # plain ASCII, whatever the shell's language
            return 0
    except ReleaseProblem as problem:
        print(f"❌ {problem}", file=sys.stderr)
        return 1
    print(__doc__.split("Usage (from the repo root):")[1], file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
