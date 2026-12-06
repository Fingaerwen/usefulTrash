"""Builds a release of Talon or Ambrosia, or both at once (the joint release), with every check before and after (plan
12b, RL3, apps/diet/docs/plan.md 4c, 4h):

1. Checks: on main, nothing uncommitted, everything pushed, all tests pass, each version is new (no tag for it yet,
   or only one on this very commit, and the versionCode above the app's last release), and the package guard
   (CS1.1). A tag already on this commit is picked up from there, so a run that stopped after tagging, or one after
   GitHub made the tag, goes on to the site (RL5.1).
2. Writes the public config from .env into each app (tools/makePublicConfig.py).
3. Builds each signed APK and PC view. The signing values come from the private signing folder
   (tools/makeSigningKey.py) and reach the build through its environment only: never typed, never on a
   command line, never printed (F20, checked in Flet 1.0.3: its logs never show the environment). One release key
   signs both apps.
4. Checks after: the package guard and the leak scan on each build (secret formats, private .env values,
   the signing password), each APK's signing certificate must match apps/gym/signingCertificate.txt, and the
   third-party Python packages inside each APK and PC view must be the ones tools/bundledPackages.txt lists (SR1.8):
   Flet's build takes the newest from PyPI each time, so a new version stops the release until it's been looked at.
5. Tags each version. Then, once you confirm any cloud upgrade for this release is done (14c), publishes the site
   to the gh-pages branch as one commit replacing the last (P6.1, 4c): the start page as its index, about.html,
   privacy.html and driveToken.html at the top, and both PC views, /talon/ and /ambrosia/. An app that isn't in
   this release keeps the PC view it has there.
6. Makes each GitHub release with its APK through gh, signed in with a token that can only write usefulTrash's
   contents (RL6.1): titled like "Ambrosia 0.4-alpha", not a pre-release, so Obtainium updates the phone. One you
   published first gets its APK if it lacks it and is never replaced. Afterwards GitHub's checksum of the APK must
   match this build's. Without gh signed in, or if GitHub refuses, it tells you the steps on the website instead.

Usage (from the repo root): python3 tools/buildRelease.py talon|ambrosia [talon|ambrosia] [--cloudReady | --buildOnly]
  --cloudReady: you've already confirmed the cloud upgrade for this release is done (or there is none).
  --buildOnly: steps 1 to 4 only, a trial run: nothing is tagged or published.
"""

import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
import zipfile
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

import leakScan
import makePublicConfig
import packageGuard

repoRoot = Path(__file__).resolve().parents[1]
python = repoRoot / ".venv" / "bin" / "python"
flet = repoRoot / ".venv" / "bin" / "flet"
signingEnvPath = Path.home() / ".local" / "share" / "usefulTrash" / "signing" / "signing.env"
fingerprintPath = repoRoot / "apps" / "gym" / "signingCertificate.txt"  # the release key's, for both apps
bundledListPath = repoRoot / "tools" / "bundledPackages.txt"  # the third-party packages a build may hold (SR1.8)
buildKinds = {"apk": "APK", "web": "PC view", "iphone": "iPhone app"}  # the list's kinds of build, in plain words
githubRepo = "Fingaerwen/usefulTrash"
siteAddress = "https://fingaerwen.github.io/usefulTrash/"
sitePages = ("about.html", "privacy.html", "driveToken.html")  # at the addresses Google has registered (4c)


@dataclass(frozen=True, slots=True)
class App:
    """One app the script releases."""

    key: str  # what the command line says
    title: str  # release titles and APK names: "Talon 0.4-alpha", Talon-0.4-alpha.apk
    folder: Path
    tagPrefix: str  # one repo, several apps: tags say which app
    sitePath: str  # its PC view's folder on the site

    @property
    def configPath(self) -> Path:
        return self.folder / "src" / "publicConfig.json"


apps = {
    # Talon keeps Gym Tracker's gym-v tags (AM1.4), so its versions carry on from 0.3-alpha
    "talon": App("talon", "Talon", repoRoot / "apps" / "gym", "gym-v", "talon"),
    "ambrosia": App("ambrosia", "Ambrosia", repoRoot / "apps" / "diet", "ambrosia-v", "ambrosia"),
}


class ReleaseStopped(Exception):
    """A check failed. The message says which, in plain words."""


def run(command: list[str], **options) -> subprocess.CompletedProcess:
    return subprocess.run(command, cwd=options.pop("cwd", repoRoot), text=options.pop("text", True), **options)


def git(*arguments: str) -> str:
    result = run(["git", *arguments], capture_output=True)
    if result.returncode != 0:
        raise ReleaseStopped(f"git {arguments[0]} failed: {result.stderr.strip()[:300]}")
    return result.stdout.strip()


def versionInfo(app: App) -> tuple[str, int]:
    settings = tomllib.loads((app.folder / "pyproject.toml").read_text(encoding="utf-8"))
    return settings["project"]["version"], settings["tool"]["flet"]["build_number"]


def versionCode(version: str) -> int | None:
    """Android's versionCode for a version (12b, V3b): the middle number times 100 plus the third, so 0.7-alpha → 700,
    a small fix after it 0.7.1-alpha → 701 and the next full step 0.8-alpha → 800. None when it isn't a version like
    0.7-alpha or 0.7.1-alpha (a full step has no third number, so no 0.7.0-alpha)."""
    match = re.fullmatch(r"0\.(\d+)(?:\.([1-9]\d?))?-alpha", version)
    return None if match is None else int(match.group(1)) * 100 + int(match.group(2) or 0)


def releasedBuildNumbers(tags: list[str], tagPrefix: str) -> list[int]:
    """The versionCodes of an app's earlier releases, from their tags (gym-v0.7.1-alpha → 701). The releases from before
    the third number (Talon up to 0.6-alpha, Ambrosia up to 0.3-alpha) had the middle number as theirs, which is
    below what this gives them, so the check that a new versionCode is higher still holds."""
    codes = (versionCode(tag.removeprefix(tagPrefix)) for tag in tags if tag.startswith(tagPrefix))
    return [code for code in codes if code is not None]


def tagState(tag: str, existingTags: list[str], tagCommit: str | None, head: str) -> str:
    """Where this release's tag stands (RL5.1): new, alreadyHere when it's on the commit being released (GitHub makes
    it when you publish the release before the script has tagged, or an earlier run tagged and stopped before the
    site), or elsewhere when it's on another commit, so the version has to be raised first."""
    if tag not in existingTags:
        return "new"
    return "alreadyHere" if tagCommit == head else "elsewhere"


def readSigningValues() -> dict[str, str]:
    """The FLET_ANDROID_SIGNING_* values, from the private signing folder."""
    if not signingEnvPath.exists():
        raise ReleaseStopped("No signing key yet: run python3 tools/makeSigningKey.py once first.")
    values = {}
    for line in signingEnvPath.read_text(encoding="utf-8").splitlines():
        name, _, value = line.partition("=")
        if name.startswith("FLET_ANDROID_SIGNING_"):
            values[name] = value
    needed = {"FLET_ANDROID_SIGNING_KEY_STORE", "FLET_ANDROID_SIGNING_KEY_STORE_PASSWORD",
              "FLET_ANDROID_SIGNING_KEY_PASSWORD", "FLET_ANDROID_SIGNING_KEY_ALIAS"}
    if set(values) != needed or not Path(values["FLET_ANDROID_SIGNING_KEY_STORE"]).exists():
        raise ReleaseStopped(f"The signing folder looks incomplete: {signingEnvPath.parent}")
    return values


def javaEnvironment() -> dict[str, str]:
    """apksigner needs Java. On this PC that's the JDK Flet installed for Android builds (~/java/<version>),
    which isn't on the PATH."""
    jdks = sorted((Path.home() / "java").glob("*/bin/java"))
    if not jdks:
        return dict(os.environ)
    home = jdks[-1].parent.parent
    return {**os.environ, "JAVA_HOME": str(home), "PATH": f"{home / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}"}


def certificateDigest(apk: Path) -> str:
    """The APK's signing certificate SHA-256, from Android's apksigner, as AA:BB:… like keytool shows it."""
    candidates = sorted((Path.home() / "Android" / "sdk" / "build-tools").glob("*/apksigner"))
    if not candidates:
        raise ReleaseStopped("apksigner not found (it comes with the Android SDK Flet installed).")
    result = run([str(candidates[-1]), "verify", "--print-certs", str(apk)], capture_output=True, env=javaEnvironment())
    match = re.search(r"Signer #1 certificate SHA-256 digest: ([0-9a-f]{64})", result.stdout)
    if result.returncode != 0 or match is None:
        raise ReleaseStopped("The APK's signature couldn't be verified.")
    digest = match.group(1).upper()
    return ":".join(digest[i:i + 2] for i in range(0, len(digest), 2))


def distInfoPackages(entries: Iterable[str], folder: str = "") -> set[tuple[str, str]]:
    """(name, version) of every package with a .dist-info folder among a zip's entries, inside `folder` there. Our own
    packages are left out, the package guard checks those (CS1.1)."""
    found = set()
    for entry in entries:
        if not entry.startswith(folder):
            continue
        top = entry[len(folder):].split("/", 1)[0]
        if top.endswith(".dist-info") and "-" in top:
            name, version = top.removesuffix(".dist-info").split("-", 1)
            name = re.sub(r"[-_.]+", "_", name).lower()
            if not name.startswith("usefultrash"):
                found.add((name, version))
    return found


def bundledPackages(apk: Path, web: Path) -> set[tuple[str, str, str]]:
    """The third-party Python packages inside a build (SR1.8): ("apk", name, version) from the APK's sitepackages.zip
    and ("web", name, version) from the PC view's app.zip."""
    with zipfile.ZipFile(apk) as archive:
        sitePackages = archive.read("assets/sitepackages.zip")
    with zipfile.ZipFile(io.BytesIO(sitePackages)) as inside:
        inApk = distInfoPackages(inside.namelist())
    return {("apk", *package) for package in inApk} | webPackages(web)


def webPackages(web: Path) -> set[tuple[str, str, str]]:
    """The third-party Python packages inside a PC view (SR1.8): ("web", name, version) from its app.zip."""
    with zipfile.ZipFile(web / "assets" / "app" / "app.zip") as archive:
        return {("web", *package) for package in distInfoPackages(archive.namelist(), "__pypackages__/")}


def iphonePackages(build: Path) -> set[tuple[str, str, str]]:
    """The third-party Python packages inside an iPhone build (SR1.8, IP3.3): ("iphone", name, version) from the
    phone's own folder of them. The simulator's are the same packages."""
    folder = build / "site-packages" / "iphoneos.arm64"
    return {("iphone", *package) for package in distInfoPackages(path.name for path in folder.iterdir())}


def readBundledList(path: Path = bundledListPath, kinds: Iterable[str] = buildKinds) -> set[tuple[str, str, str]]:
    """tools/bundledPackages.txt: "apk", "web" or "iphone", a name and a version on each line, and # for notes. Only
    the lines of the given kinds."""
    found = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            where, name, version = line.split()
            if where in kinds:
                found.add((where, name, version))
    return found


def bundledListText(packages: set[tuple[str, str, str]]) -> str:
    """Packages as the list's lines, sorted."""
    return "".join(f"{where} {name} {version}\n" for where, name, version in sorted(packages))


def packageChanges(listed: set[tuple[str, str, str]], built: set[tuple[str, str, str]]) -> list[str]:
    """How a build's packages differ from the list, in plain words."""
    before = {(where, name): version for where, name, version in listed}
    after = {(where, name): version for where, name, version in built}
    changes = []
    for where, name in sorted(before.keys() | after.keys()):
        old, new = before.get((where, name)), after.get((where, name))
        kind = buildKinds[where]
        if old is None:
            changes.append(f"{name} {new} is new in the {kind}")
        elif new is None:
            changes.append(f"{name} {old} is gone from the {kind}")
        elif old != new:
            changes.append(f"{name} {old} → {new} in the {kind}")
    return changes


def step(text: str) -> None:
    print(f"\n▶ {text}")


def checksBefore(releases: list[tuple[App, str, int]]) -> set[str]:
    """Every check before building. Returns the tags that are already on this commit, which step 5 leaves as they
    are (RL5.1)."""
    step("1. Checks before building")
    if git("rev-parse", "--abbrev-ref", "HEAD") != "main":
        raise ReleaseStopped("Releases are built from main.")
    if git("status", "--porcelain"):
        raise ReleaseStopped("There are uncommitted changes.")
    git("fetch", "--quiet", "--tags", "origin")  # with the tags, so one GitHub made is seen too
    head = git("rev-parse", "HEAD")
    if head != git("rev-parse", "origin/main"):
        raise ReleaseStopped("main isn't the same as on GitHub: push (or pull) first.")
    alreadyTagged = set()
    for app, tag, buildNumber in releases:
        tags = git("tag", "--list", f"{app.tagPrefix}*").split()
        state = tagState(tag, tags, git("rev-list", "-n", "1", tag) if tag in tags else None, head)
        if state == "elsewhere":
            raise ReleaseStopped(f"{tag} already exists on another commit: raise {app.title}'s version first.")
        if state == "alreadyHere":
            alreadyTagged.add(tag)
        earlier = [other for other in tags if other != tag]
        if any(number >= buildNumber for number in releasedBuildNumbers(earlier, app.tagPrefix)):
            raise ReleaseStopped(f"{app.title}'s versionCode must be above every earlier release's.")
        problems = packageGuard.checkBeforeBuild(app.folder)
        if problems:
            raise ReleaseStopped(f"Package guard ({app.title}): " + "; ".join(problems))
    print("  tests…")
    if run([str(python), "-m", "pytest", "-q", "-p", "no:cacheprovider"], capture_output=True).returncode != 0:
        raise ReleaseStopped("A test failed: run the tests to see which.")
    print("  ✓ main, pushed, tests pass, versions are new, package guard")
    for tag in sorted(alreadyTagged):
        print(f"  {tag} is already on this commit, so it's picked up from there")
    return alreadyTagged


def build(app: App, signing: dict[str, str]) -> Path:
    step(f"2. {app.title}: public config from .env")
    problems = makePublicConfig.writePublicConfig(app.configPath)
    if problems:
        raise ReleaseStopped("Public config: " + "; ".join(problems))
    print("  ✓ written (values not shown)")

    step(f"3. {app.title}: building the signed APK and the PC view")
    for leftover in ("apk", "web", "site-packages"):  # nothing old can be checked or published by mistake
        shutil.rmtree(app.folder / "build" / leftover, ignore_errors=True)
    environment = {**os.environ, **signing}  # the signing values travel only here
    if run([str(flet), "build", "apk", "--yes"], cwd=app.folder, env=environment).returncode != 0:
        raise ReleaseStopped(f"{app.title}'s APK build failed (see its output above).")
    if run([str(flet), "build", "web", "--yes"], cwd=app.folder).returncode != 0:
        raise ReleaseStopped(f"{app.title}'s PC view build failed (see its output above).")
    apks = sorted((app.folder / "build" / "apk").glob("*.apk"))
    if len(apks) != 1:
        raise ReleaseStopped(f"Expected one APK for {app.title}, found {len(apks)}.")
    return apks[0]


def checksAfter(app: App, apk: Path, signing: dict[str, str]) -> None:
    step(f"4. {app.title}: checks after building")
    problems = packageGuard.checkAfterBuild(app.folder)
    if problems:
        raise ReleaseStopped("Package guard: " + "; ".join(problems))
    passwords = {name: value.encode() for name, value in signing.items() if name.endswith("PASSWORD")}
    findings = leakScan.scan([apk, app.folder / "build" / "web"], extra=passwords)
    if findings:
        raise ReleaseStopped("Leak scan: " + "; ".join(findings))
    expected = fingerprintPath.read_text(encoding="utf-8").strip()
    if certificateDigest(apk) != expected:
        raise ReleaseStopped("The APK isn't signed with the release key (its certificate doesn't match).")
    built = bundledPackages(apk, app.folder / "build" / "web")
    changes = packageChanges(readBundledList(kinds=("apk", "web")), built)
    if changes:
        raise ReleaseStopped(f"{app.title}'s build holds other packages than tools/bundledPackages.txt lists (SR1.8): "
                             + ", ".join(changes) + ". Look at each new version first. Once it's fine, these are the "
                             "list's apk and web lines:\n" + bundledListText(built))
    print("  ✓ package guard, leak scan, signed with the release key, the listed packages")


# --- The GitHub releases (RL6.1) ---------------------------------------------------------------

def fileDigest(path: Path) -> str:
    """A file's SHA-256, as GitHub gives it for a release's files after "sha256:"."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def releaseAction(release: Mapping | None, title: str, apkName: str, digest: str) -> tuple[str, list[str]]:
    """What step 6 does with an app's GitHub release, from what GitHub says about it: create when there's none yet,
    upload when you published it first without the APK, done when the APK is on it. Also anything about the release
    that needs a look, in plain words: an APK that isn't this build's, another title than Obtainium's filter
    expects (6b) or a pre-release, which Obtainium skips."""
    if release is None:
        return "create", []
    notes = []
    if release.get("name") != title:
        notes.append(f"its title is {release.get('name')!r}, not {title!r}")
    if release.get("prerelease"):
        notes.append("it's a pre-release, which Obtainium skips")
    onIt = {asset["name"]: asset.get("digest") for asset in release.get("assets", [])}
    if apkName not in onIt:
        return "upload", notes
    if onIt[apkName] is None:
        notes.append(f"GitHub gives no checksum for its {apkName}, so compare it with this build's by hand")
    elif onIt[apkName] != f"sha256:{digest}":
        notes.append(f"its {apkName} isn't the one this run built and checked")
    return "done", notes


def githubCommand(*arguments: str) -> subprocess.CompletedProcess:
    """gh, GitHub's command line tool. It never asks anything, and what it says is kept, not printed."""
    environment = {**os.environ, "GH_PROMPT_DISABLED": "1", "GH_NO_UPDATE_NOTIFIER": "1"}
    return run(["gh", *arguments], capture_output=True, env=environment)


def githubReady() -> str | None:
    """Why the script can't make the GitHub releases itself, or None when it can."""
    if shutil.which("gh") is None:
        return "gh isn't installed"
    if githubCommand("auth", "status", "--hostname", "github.com").returncode != 0:
        return "gh isn't signed in to GitHub, or its token ran out (docs/setup.md 5)"
    return None


def githubReleaseNow(tag: str) -> dict | None:
    """What GitHub says about the release of a tag, or None when there's none."""
    result = githubCommand("api", f"repos/{githubRepo}/releases/tags/{tag}")
    if result.returncode == 0:
        return json.loads(result.stdout)
    if "HTTP 404" in result.stderr:
        return None
    raise ReleaseStopped(f"asking GitHub about {tag} failed: {result.stderr.strip()[:300]}")


def githubRelease(app: App, tag: str, version: str, apk: Path) -> list[str]:
    """Makes the app's GitHub release from its tag with its APK, as you did on the website: titled like
    "Ambrosia 0.4-alpha", not a pre-release, no notes. One you published first only gets the APK if it lacks it.
    Returns what about it needs a look."""
    title, digest = f"{app.title} {version}", fileDigest(apk)
    action, notes = releaseAction(githubReleaseNow(tag), title, apk.name, digest)
    if action == "done":
        print(f"  ✓ {title} was already out on GitHub with {apk.name}")
        return notes
    if action == "create":
        command = ["release", "create", tag, str(apk), "--verify-tag", "--title", title, "--notes", ""]
    else:
        command = ["release", "upload", tag, str(apk)]
    result = githubCommand(*command, "--repo", githubRepo)
    if result.returncode != 0:
        raise ReleaseStopped(f"gh release {command[1]} failed: {result.stderr.strip()[:300]}")
    action, notes = releaseAction(githubReleaseNow(tag), title, apk.name, digest)
    if action != "done":
        raise ReleaseStopped(f"GitHub doesn't show {apk.name} on {title} afterwards")
    print(f"  ✓ {title} is out on GitHub with {apk.name}")
    return notes


# --- The site (P6.1, 4c) ------------------------------------------------------------------------

def assembleSite(site: Path, pcViews: Mapping[str, Path]) -> None:
    """The site's files in a fresh folder: the start page as index.html with its images, the pages Google knows at
    their addresses, and each PC view in its own folder (pcViews: its folder name → the build to copy)."""
    site.mkdir(parents=True, exist_ok=True)
    shutil.copy(repoRoot / "site" / "start.html", site / "index.html")
    shutil.copytree(repoRoot / "site" / "images", site / "images")
    for page in sitePages:
        shutil.copy(repoRoot / "site" / page, site / page)
    for name, web in pcViews.items():
        shutil.copytree(web, site / name)
    (site / ".nojekyll").write_text("")


def publishedPcView(app: App, into: Path) -> bool:
    """Copies the PC view the site has now for an app that isn't in this release. False if there's none yet."""
    if not git("ls-tree", "-d", "origin/gh-pages", app.sitePath):
        return False
    archive = run(["git", "archive", "--format=tar", "origin/gh-pages", app.sitePath], capture_output=True, text=False)
    if archive.returncode != 0:
        raise ReleaseStopped(f"Reading {app.title}'s published PC view failed.")
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as bundle:
        bundle.extractall(into, filter="data")
    return True


def publishSite(built: list[App], tags: list[str]) -> None:
    """The gh-pages branch: one commit holding the whole site, replacing the last one (P6.1)."""
    step("5b. Publishing the site")
    oldCommit = git("rev-parse", "origin/gh-pages")
    with tempfile.TemporaryDirectory() as folder:
        kept = Path(folder) / "kept"
        pcViews = {app.sitePath: app.folder / "build" / "web" for app in built}
        for app in apps.values():
            if app not in built:
                if publishedPcView(app, kept):
                    pcViews[app.sitePath] = kept / app.sitePath
                    print(f"  {app.title}'s PC view stays as it's published")
                else:
                    print(f"  {app.title} has no PC view on the site yet: its link on the start page waits for it")
        site = Path(folder) / "site"
        assembleSite(site, pcViews)
        (site / ".pre-commit-config.yaml").write_text(git("show", "origin/gh-pages:.pre-commit-config.yaml") + "\n")
        findings = leakScan.scan([site])
        if findings:
            raise ReleaseStopped("Leak scan of the website: " + "; ".join(findings))
        message = (f"Publish the site ({', '.join(tags)})\n\nThe start page, about.html, privacy.html and "
                   "driveToken.html from site/ on main, and the PC views built with flet build web (no CDNs) at "
                   "/usefulTrash/talon/ and /usefulTrash/ambrosia/. This branch is replaced on every update.\n")
        pushSite(site, message, oldCommit)
    print(f"  ✓ published: {siteAddress}")


def siteCommit() -> str | None:
    """The gh-pages commit on GitHub as last fetched, or None before the first publish (a fork's, IP3.5)."""
    result = run(["git", "rev-parse", "--verify", "--quiet", "origin/gh-pages^{commit}"], capture_output=True)
    return result.stdout.strip() or None if result.returncode == 0 else None


def pushSite(site: Path, message: str, oldCommit: str | None) -> None:
    """Publishes the site folder as the gh-pages branch: one commit holding exactly it, replacing the last one (P6.1).
    It only replaces oldCommit, the one the site was read from, and only makes the branch if there's none yet."""
    with tempfile.TemporaryDirectory() as folder:
        # A separate index and work tree, so the commit holds exactly the website and nothing of main.
        environment = {**os.environ, "GIT_DIR": str(repoRoot / ".git"), "GIT_INDEX_FILE": str(Path(folder) / "index"),
                       "GIT_WORK_TREE": str(site)}
        if run(["git", "add", "--all", "--force", "."], cwd=site, env=environment, capture_output=True).returncode != 0:
            raise ReleaseStopped("Preparing the website commit failed.")
        tree = run(["git", "write-tree"], env=environment, capture_output=True).stdout.strip()
        commit = run(["git", "commit-tree", tree, "-m", message], capture_output=True).stdout.strip()
        if not commit:
            raise ReleaseStopped("Making the website commit failed.")
    git("push", f"--force-with-lease=gh-pages:{oldCommit or ''}", "origin", f"{commit}:refs/heads/gh-pages")


def chosenApps(arguments: list[str]) -> list[App]:
    """The apps named on the command line, Talon first. At least one, each once."""
    names = [argument for argument in arguments if not argument.startswith("--")]
    if not names or any(name not in apps for name in names) or len(set(names)) != len(names):
        raise ReleaseStopped("Name the app: python3 tools/buildRelease.py talon|ambrosia [talon|ambrosia] "
                             "[--cloudReady | --buildOnly]")
    return [app for app in apps.values() if app.key in names]


def main() -> int:
    try:
        chosen = chosenApps(sys.argv[1:])
        releases = []
        for app in chosen:
            version, buildNumber = versionInfo(app)
            releases.append((app, f"{app.tagPrefix}{version}", buildNumber))
        alreadyTagged = checksBefore(releases)
        notReady = None if "--buildOnly" in sys.argv else githubReady()
        if notReady:
            print(f"  ! {notReady}, so the GitHub releases will be yours to make on the website at the end")
        signing = readSigningValues()
        releaseApks = {}
        for app, _, _ in releases:
            apk = build(app, signing)
            checksAfter(app, apk, signing)
            releaseApk = app.folder / "build" / "release" / f"{app.title}-{versionInfo(app)[0]}.apk"
            releaseApk.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(apk, releaseApk)
            releaseApks[app.key] = releaseApk
        if "--buildOnly" in sys.argv:
            names = ", ".join(str(path.relative_to(repoRoot)) for path in releaseApks.values())
            print(f"\n✅ Built and checked: {names}. Nothing was tagged or published.")
            return 0

        step("5. Tagging and publishing")
        for app, tag, _ in releases:
            if tag in alreadyTagged:
                print(f"  ✓ {tag} was already tagged")
                continue
            git("tag", "-a", tag, "-m", f"{app.title} {versionInfo(app)[0]}")
            git("push", "origin", tag)
            print(f"  ✓ tagged {tag}")
        cloudReady = "--cloudReady" in sys.argv
        if not cloudReady:
            answer = input("  Is the cloud upgrade for this release done (or is there none)? Type yes: ")
            cloudReady = answer.strip().lower() == "yes"
        if not cloudReady:
            print("  Site and GitHub releases NOT published. Run the cloud upgrade, then this script again.")
            return 0
        publishSite(chosen, [tag for _, tag, _ in releases])
    except ReleaseStopped as stopped:
        print(f"\n❌ Release stopped: {stopped}")
        return 1

    step("6. The GitHub releases")
    notReady = githubReady()
    yours, looks = [], []
    for app, tag, _ in releases:
        version = versionInfo(app)[0]
        if notReady:
            yours.append((app, tag, version))
            continue
        try:
            looks += [f"{app.title} {version}'s release: {note}" for note in
                      githubRelease(app, tag, version, releaseApks[app.key])]
        except ReleaseStopped as failed:
            print(f"  ✗ {app.title}: {failed}")
            yours.append((app, tag, version))
    if notReady:
        print(f"  {notReady}, so they're yours on the website:")
    for app, tag, version in yours:
        print(f"  {app.title}: open https://github.com/{githubRepo}/releases/new?tag={tag} (if it's out already, "
              "add the APK to it)")
        print(f"    Title: {app.title} {version}. Leave \"Set as a pre-release\" OFF (Obtainium skips pre-releases).")
        print(f"    Drag in {releaseApks[app.key].relative_to(repoRoot)} and publish.")
    for look in looks:
        print(f"  ! {look}")
    print("  Obtainium then updates the phone.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
