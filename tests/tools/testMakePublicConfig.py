"""Tests for the public config writer (tools/makePublicConfig.py, K2a): exactly three public values, checked,
and anything secret-looking refused without ever repeating it. Fake values are built while the tests run,
so nothing key-shaped is in this file."""

import makePublicConfig

fakeUrl = "https://" + "abcdefghij" + ".supabase.co"
fakeKey = "sb_" + "publishable_" + "x" * 20
fakeClientId = "123-abc" + ".apps.googleusercontent.com"


def envText(**values) -> str:
    defaults = {"SUPABASE_URL": fakeUrl, "SUPABASE_PUBLISHABLE_KEY": fakeKey, "GOOGLE_WEB_CLIENT_ID": fakeClientId}
    defaults.update(values)
    return "# comment\n" + "\n".join(f"{name}={value}" for name, value in defaults.items()) + "\nOTHER=ignored\n"


def testOnlyTheThreePublicValuesAreCopied():
    config, problems = makePublicConfig.buildConfig(envText())
    assert problems == []
    assert config == {"supabaseUrl": fakeUrl, "supabasePublishableKey": fakeKey, "googleWebClientId": fakeClientId}


def testASecretLookingValueIsRefusedWithoutRepeatingIt():
    adminLookalike = "sb_" + "secret_" + "y" * 20
    config, problems = makePublicConfig.buildConfig(envText(SUPABASE_PUBLISHABLE_KEY=adminLookalike))
    assert problems == ["SUPABASE_PUBLISHABLE_KEY looks like a SECRET. Remove it from .env. The app must never contain it."]
    assert "supabasePublishableKey" not in config
    assert adminLookalike not in "".join(problems)


def testMissingAndMalformedValues():
    _, problems = makePublicConfig.buildConfig(envText(SUPABASE_URL="", GOOGLE_WEB_CLIENT_ID="not an id"))
    assert problems == ["SUPABASE_URL is missing or empty in .env",
                        "GOOGLE_WEB_CLIENT_ID doesn't look right (expected <numbers>-<letters>.apps.googleusercontent.com)"]


def testTheOutputFileIsIgnoredByGit():
    from pathlib import Path
    import subprocess
    repoRoot = Path(__file__).resolve().parents[2]
    for app in ("gym", "diet"):  # Talon's and Ambrosia's
        result = subprocess.run(["git", "check-ignore", "-q", f"apps/{app}/src/publicConfig.json"], cwd=repoRoot)
        assert result.returncode == 0, app


def testTheCheckBuildsStandInsHaveTheSameNamesAndReachNoCloud():
    names = {configName for configName, _, _ in makePublicConfig.allowedValues.values()}
    assert set(makePublicConfig.standIns) == names
    assert all(makePublicConfig.standIns.values())  # the apps see cloud settings and show their sign-in screen
    assert makePublicConfig.standIns["supabaseUrl"].endswith(".invalid")  # a name that never exists (RFC 2606)


def testStandInsAreWrittenTheWayTheAppsReadThem(tmp_path):
    output = tmp_path / "publicConfig.json"
    makePublicConfig.writeStandIns(output)
    import json
    assert json.loads(output.read_text(encoding="utf-8")) == makePublicConfig.standIns


def testAForksActionsVariablesAreCheckedTheSameWay(tmp_path):
    """IP3.5: a fork's publishing run reads the three values from its Actions variables, never from secrets."""
    output = tmp_path / "publicConfig.json"
    environment = {"SUPABASE_URL": fakeUrl, "SUPABASE_PUBLISHABLE_KEY": fakeKey, "GOOGLE_WEB_CLIENT_ID": fakeClientId,
                   "HOME": "/home/someone"}
    assert makePublicConfig.writePublicConfig(output, environment) == []
    import json
    assert json.loads(output.read_text(encoding="utf-8")) == {
        "supabaseUrl": fakeUrl, "supabasePublishableKey": fakeKey, "googleWebClientId": fakeClientId}
    missing = tmp_path / "missing.json"
    assert makePublicConfig.writePublicConfig(missing, {"SUPABASE_URL": fakeUrl}) == [
        "SUPABASE_PUBLISHABLE_KEY is missing or empty in the Actions variables",
        "GOOGLE_WEB_CLIENT_ID is missing or empty in the Actions variables"]
    assert not missing.exists()
