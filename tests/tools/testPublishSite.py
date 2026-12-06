"""Tests for a fork's website (tools/publishSite.py, IP3.5) and the site push it shares with the release script
(buildRelease.pushSite, P6.1): real public values only, the SideStore source new or kept, and gh-pages made the first
time, then replaced by one commit each time, never over a site it didn't read."""

import json
import subprocess

import pytest

import buildRelease
import makePublicConfig
import publishSite

realConfig = {"supabaseUrl": "https://" + "abcdefghij" + ".supabase.co", "supabasePublishableKey": "sb_" + "publishable_x",
              "googleWebClientId": "123-abc" + ".apps.googleusercontent.com"}


def appWithConfig(tmp_path, config):
    folder = tmp_path / "apps" / "gym"
    (folder / "src").mkdir(parents=True)
    if config is not None:
        (folder / "src" / "publicConfig.json").write_text(json.dumps(config), encoding="utf-8")
    return buildRelease.App("talon", "Talon", folder, "gym-v", "talon")


def testOnlyRealPublicValuesArePublished(tmp_path, monkeypatch):
    monkeypatch.setattr(publishSite, "repoRoot", tmp_path)
    publishSite.checkConfig(appWithConfig(tmp_path, realConfig))
    for config, problem in ((None, "has no publicConfig.json"),
                            (makePublicConfig.standIns, "stand-ins"),
                            ({"supabaseUrl": realConfig["supabaseUrl"]}, "isn't right")):
        with pytest.raises(buildRelease.ReleaseStopped, match=problem):
            publishSite.checkConfig(appWithConfig(tmp_path / problem.replace(" ", ""), config))


def builtViews(tmp_path):
    views = {}
    for name in ("talon", "ambrosia"):
        views[name] = tmp_path / f"{name}Web"
        views[name].mkdir()
        (views[name] / "index.html").write_text(f"<title>{name}</title>")
    return views


def testANewSourceGoesOnTheSite(tmp_path):
    source = tmp_path / "new.json"
    source.write_text('{"name": "usefulTrash", "apps": []}')
    site = tmp_path / "site"
    notes = publishSite.assemble(site, builtViews(tmp_path), source, None)
    assert json.loads((site / "sidestore.json").read_text()) == {"name": "usefulTrash", "apps": []}
    assert (site / "talon" / "index.html").exists() and (site / "index.html").exists()
    assert notes == ["the new SideStore source, sidestore.json"]


def testWithoutASourceAndNoSiteYetItSaysWhereItComesFrom(tmp_path):
    site = tmp_path / "site"
    notes = publishSite.assemble(site, builtViews(tmp_path), None, None)
    assert not (site / "sidestore.json").exists()
    assert "Run workflow" in notes[0]


@pytest.fixture
def forkRepo(tmp_path, monkeypatch):
    """A clone whose origin is a bare repo on disk, standing in for the fork on GitHub."""
    origin, clone = tmp_path / "origin.git", tmp_path / "clone"
    subprocess.run(["git", "init", "--quiet", "--bare", str(origin)], check=True)
    subprocess.run(["git", "init", "--quiet", str(clone)], check=True)
    subprocess.run(["git", "-C", str(clone), "remote", "add", "origin", str(origin)], check=True)
    for name in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{name}_NAME", "test")
        monkeypatch.setenv(f"GIT_{name}_EMAIL", "test@example.invalid")
    monkeypatch.setattr(buildRelease, "repoRoot", clone)
    return origin


def siteWith(tmp_path, name, files):
    site = tmp_path / name
    site.mkdir()
    for path, text in files.items():
        (site / path).write_text(text)
    return site


def testTheFirstPublishMakesTheBranchAndLaterOnesReplaceIt(tmp_path, forkRepo):
    assert publishSite.fetchSite() is None
    buildRelease.pushSite(siteWith(tmp_path, "first", {"index.html": "1", "sidestore.json": "{}"}), "first", None)
    first = publishSite.fetchSite()
    assert first is not None
    kept = tmp_path / "kept"
    assert publishSite.keepFromSite(first, "sidestore.json", kept) and (kept / "sidestore.json").read_text() == "{}"
    assert not publishSite.keepFromSite(first, "missing.json", kept)
    buildRelease.pushSite(siteWith(tmp_path, "second", {"index.html": "2"}), "second", first)
    assert publishSite.fetchSite() not in (None, first)
    files = subprocess.run(["git", "--git-dir", str(forkRepo), "ls-tree", "--name-only", "gh-pages"],
                           capture_output=True, text=True, check=True).stdout.split()
    assert files == ["index.html"]  # exactly the new site
    parents = subprocess.run(["git", "--git-dir", str(forkRepo), "rev-list", "--count", "gh-pages"],
                             capture_output=True, text=True, check=True).stdout.strip()
    assert parents == "1"  # one commit, replacing the last


def testItNeverPublishesOverASiteItDidntRead(tmp_path, forkRepo):
    buildRelease.pushSite(siteWith(tmp_path, "first", {"index.html": "1"}), "first", None)
    with pytest.raises(buildRelease.ReleaseStopped, match="git push failed"):
        buildRelease.pushSite(siteWith(tmp_path, "second", {"index.html": "2"}), "second", None)  # it thinks there's none


def testSourceNeedsAFile():
    assert publishSite.main(["--source"]) == 1


def testBuiltAndBuildOnlyDontGoTogether(capsys):
    assert publishSite.main(["--buildOnly", "--built"]) == 1
    assert "don't go together" in capsys.readouterr().out


def testBuiltNeedsTheBuildFirst(tmp_path):
    app = appWithConfig(tmp_path, realConfig)
    with pytest.raises(buildRelease.ReleaseStopped, match="no PC view built yet"):
        publishSite.checkPcView(app)
