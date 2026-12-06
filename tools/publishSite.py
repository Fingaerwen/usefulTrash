"""Builds both PC views and publishes the website to this repo's gh-pages branch, for a fork (IP3.5). On GitHub it's
the end of the iphone workflow when the fork presses Run workflow, and in WSL on Windows it's the same command by hand
(the WSL way). The iPhone apps only build on GitHub's Mac, so their SideStore source stays as the site has it, unless
--source brings a new one (the workflow's, made with tools/iphoneRelease.py after it made the release).

1. Checks: both apps' publicConfig.json are there and real, not the iPhone check's stand-ins (tools/makePublicConfig.py
   writes them, from .env or a fork's Actions variables), and the package guard.
2. Builds both PC views with flet build web.
3. Checks after: the package guard, the PC views' Python packages must be the web lines of tools/bundledPackages.txt
   (SR1.8, so a new version from PyPI waits until the list has it), and the leak scan of the whole site.
4. Publishes the site to gh-pages as one commit replacing the last (P6.1), or makes the branch the first time: the
   start page and the pages from site/, both PC views, and the SideStore source.

Your own releases keep using tools/buildRelease.py, which shares the site's parts with this.

Usage (from the repo root): python3 tools/publishSite.py [--buildOnly | --built] [--source sidestore.json]
  --buildOnly: steps 1 to 3 only, nothing is published.
  --built: publishes the PC views an earlier --buildOnly built, after the same checks. The workflow builds first and
           makes the release only once both PC views passed, so a failed build leaves no release behind.
"""

import io
import json
import shutil
import sys
import tarfile
import tempfile
from pathlib import Path

import buildRelease
import leakScan
import makePublicConfig
import packageGuard
from buildRelease import ReleaseStopped, apps, repoRoot, run

sourceName = "sidestore.json"  # where SideStore finds the apps, at the site's top


def flet() -> str:
    """The flet command of the Python running this, else the one on the PATH."""
    beside = Path(sys.executable).with_name("flet")
    found = str(beside) if beside.exists() else shutil.which("flet")
    if not found:
        raise ReleaseStopped("flet isn't installed: run pip install -r requirements.txt first.")
    return found


def checkConfig(app: buildRelease.App) -> None:
    """The app's publicConfig.json holds the three public values, and they aren't the stand-ins."""
    folder = app.folder.relative_to(repoRoot).as_posix()
    try:
        config = json.loads(app.configPath.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ReleaseStopped(f"{app.title} has no publicConfig.json: run python3 tools/makePublicConfig.py {folder} "
                             "first.") from None
    names = {configName for configName, _, _ in makePublicConfig.allowedValues.values()}
    if not isinstance(config, dict) or set(config) != names:
        raise ReleaseStopped(f"{app.title}'s publicConfig.json isn't right: write it again with "
                             f"python3 tools/makePublicConfig.py {folder}.")
    if any(config[name] == standIn for name, standIn in makePublicConfig.standIns.items()):
        raise ReleaseStopped(f"{app.title}'s publicConfig.json holds the iPhone check's stand-ins: write it again with "
                             f"python3 tools/makePublicConfig.py {folder}.")


def buildPcView(app: buildRelease.App) -> Path:
    """The app's PC view, built and checked."""
    problems = packageGuard.checkBeforeBuild(app.folder)
    if problems:
        raise ReleaseStopped(f"Package guard ({app.title}): " + "; ".join(problems))
    for leftover in ("web", "site-packages"):  # nothing old can be checked or published by mistake
        shutil.rmtree(app.folder / "build" / leftover, ignore_errors=True)
    if run([flet(), "build", "web", "--yes"], cwd=app.folder).returncode != 0:
        raise ReleaseStopped(f"{app.title}'s PC view build failed (see its output above).")
    return checkPcView(app)


def checkPcView(app: buildRelease.App) -> Path:
    """The checks after building, on the app's PC view as it's built."""
    web = app.folder / "build" / "web"
    if not (web / "index.html").is_file():
        raise ReleaseStopped(f"{app.title} has no PC view built yet: run it once with --buildOnly first.")
    problems = packageGuard.checkAfterBuild(app.folder)
    if problems:
        raise ReleaseStopped(f"Package guard ({app.title}): " + "; ".join(problems))
    built = buildRelease.webPackages(web)
    changes = buildRelease.packageChanges(buildRelease.readBundledList(kinds=("web",)), built)
    if changes:
        raise ReleaseStopped(f"{app.title}'s PC view holds other packages than tools/bundledPackages.txt lists (SR1.8): "
                             + ", ".join(changes) + ". The list's owner looks at each new version first, then Sync "
                             "fork brings the new list.")
    return web


def keepFromSite(commit: str | None, path: str, into: Path) -> bool:
    """Copies a file or folder from the published site into `into`. False if the site doesn't have it."""
    if commit is None or not buildRelease.git("ls-tree", commit, path):
        return False
    archive = run(["git", "archive", "--format=tar", commit, path], capture_output=True, text=False)
    if archive.returncode != 0:
        raise ReleaseStopped(f"Reading {path} from the published site failed.")
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as bundle:
        bundle.extractall(into, filter="data")
    return True


def assemble(site: Path, pcViews: dict[str, Path], source: Path | None, oldCommit: str | None) -> list[str]:
    """The whole site in `site`. Returns what it says about the SideStore source."""
    buildRelease.assembleSite(site, pcViews)
    keepFromSite(oldCommit, ".pre-commit-config.yaml", site)  # the site branch's own secret check, when it has one
    if source is not None:
        json.loads(source.read_text(encoding="utf-8"))  # it must at least be JSON
        shutil.copy(source, site / sourceName)
        return [f"the new SideStore source, {sourceName}"]
    if keepFromSite(oldCommit, sourceName, site):
        return [f"the SideStore source stays as it's published ({sourceName})"]
    return ["no SideStore source yet: the iphone workflow's Run workflow on GitHub makes it"]


def fetchSite() -> str | None:
    """The site branch as GitHub has it now, or None before the first publish."""
    run(["git", "fetch", "--quiet", "origin", "+refs/heads/gh-pages:refs/remotes/origin/gh-pages"], capture_output=True)
    return buildRelease.siteCommit()


def main(arguments: list[str]) -> int:
    try:
        source = None
        if "--source" in arguments:
            position = arguments.index("--source")
            if position + 1 >= len(arguments):
                raise ReleaseStopped("--source needs the SideStore source file after it.")
            source = Path(arguments[position + 1]).resolve()
        if "--built" in arguments and "--buildOnly" in arguments:
            raise ReleaseStopped("--built publishes what --buildOnly built, so they don't go together.")
        print("▶ 1. Checks before building")
        for app in apps.values():
            checkConfig(app)
        if "--built" in arguments:
            print("▶ 2 and 3. Checking both PC views as they were built")
            pcViews = {app.sitePath: checkPcView(app) for app in apps.values()}
        else:
            print("▶ 2 and 3. Building both PC views, with the checks after")
            pcViews = {app.sitePath: buildPcView(app) for app in apps.values()}
        oldCommit = fetchSite()
        with tempfile.TemporaryDirectory() as folder:
            site = Path(folder) / "site"
            notes = assemble(site, pcViews, source, oldCommit)
            findings = leakScan.scan([site])
            if findings:
                raise ReleaseStopped("Leak scan of the website: " + "; ".join(findings))
            print(f"  ✓ package guard, the listed packages, leak scan, and {notes[0]}")
            if "--buildOnly" in arguments:
                print("✅ Built and checked. Nothing was published.")
                return 0
            print("▶ 4. Publishing the site")
            message = ("Publish the site\n\nThe start page, about.html, privacy.html and driveToken.html from site/ on "
                       "main, both PC views built with flet build web at talon/ and ambrosia/, and the SideStore "
                       f"source {sourceName}. This branch is replaced on every update (tools/publishSite.py).\n")
            buildRelease.pushSite(site, message, oldCommit)
    except ReleaseStopped as stopped:
        print(f"\n❌ Not published: {stopped}")
        return 1
    print("✅ Published. GitHub Pages shows it within a few minutes.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
