"""The iPhone build's own Info.plist values (IP2.5), printed one command-line word per line for `flet build ipa` and
`flet build ios-simulator` (.github/workflows/iphone.yml reads them into both build commands):

- Google's iOS sign-in: the app's iOS client ID as GIDClientID, and the same ID backwards as the URL scheme Google's
  screen comes back through. The ID comes from GOOGLE_IOS_CLIENT_ID_TALON or GOOGLE_IOS_CLIENT_ID_AMBROSIA in the
  environment (a fork's Actions variables). It's a public identifier like the Web client ID (K2a), and it's checked
  for Google's shape, so nothing else can slip into Info.plist.
- Apple Health's permission text, only for Talon with `appleHealth` on in its settings (IP1.7). Without the text the
  app never asks Apple Health, and Talon is told it isn't there.

--stand-in uses a made-up client ID for the iPhone check (IP3.4): the sign-in screen is there, and Google's page
refuses the ID if someone taps it.

Usage (from the repo root): python3 tools/iphoneBuildOptions.py apps/gym [--stand-in] > options.txt
"""

import os
import re
import sys
from collections.abc import Mapping
from pathlib import Path

repoRoot = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(repoRoot / "apps/gym/src"), str(repoRoot / "shared/src")]

from gym.settings import loadSettings  # noqa: E402
from usefulShared.settings import SettingsError  # noqa: E402

clientIdNames = {"gym": "GOOGLE_IOS_CLIENT_ID_TALON", "diet": "GOOGLE_IOS_CLIENT_ID_AMBROSIA"}
clientIdShape = re.compile(r"[0-9]+-[0-9a-z]+\.apps\.googleusercontent\.com")
standInClientId = "000000000000-standin.apps.googleusercontent.com"

# Apple shows it when Talon first asks. Flet writes Info.plist values as they are, so no & < or > in it.
healthText = ("Talon reads each day's steps and the calories you burn from Apple Health, and keeps them with your "
              "workouts in your own cloud.")


def urlScheme(clientId: str) -> str:
    """The client ID backwards, the scheme Google's sign-in comes back to the app through."""
    return ".".join(reversed(clientId.split(".")))


def buildOptions(app: str, clientId: str, appleHealth: bool) -> list[str]:
    """The `--info-plist` words for one app ("gym" or "diet"). clientId must already have Google's shape."""
    urlTypes = f'[{{ CFBundleTypeRole = "Editor", CFBundleURLSchemes = ["{urlScheme(clientId)}"] }}]'
    options = ["--info-plist", f"GIDClientID={clientId}", "--info-plist", f"CFBundleURLTypes={urlTypes}"]
    if app == "gym" and appleHealth:
        options += ["--info-plist", f"NSHealthShareUsageDescription={healthText}"]
    return options


def main(arguments: list[str], environment: Mapping[str, str]) -> int:
    folders = [argument for argument in arguments if argument != "--stand-in"]
    if len(folders) != 1 or Path(folders[0]).name not in clientIdNames:
        print("Usage: python3 tools/iphoneBuildOptions.py apps/gym|apps/diet [--stand-in]", file=sys.stderr)
        return 2
    app = Path(folders[0]).name
    if "--stand-in" in arguments:
        clientId = standInClientId
    else:
        name = clientIdNames[app]
        clientId = environment.get(name, "").strip()
        if not clientIdShape.fullmatch(clientId):  # never repeats the value
            print(f"❌ {name} is missing or doesn't look right (expected <numbers>-<letters>.apps.googleusercontent.com)",
                  file=sys.stderr)
            return 1
    try:
        appleHealth = app == "gym" and loadSettings().appleHealth
    except SettingsError as problem:
        print(f"❌ {problem}", file=sys.stderr)
        return 1
    print("\n".join(buildOptions(app, clientId, appleHealth)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], os.environ))
