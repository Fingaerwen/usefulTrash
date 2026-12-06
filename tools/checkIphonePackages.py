"""The iPhone check's package list (SR1.8, IP3.3): the third-party Python packages inside an iPhone build must be the
"iphone" lines of tools/bundledPackages.txt. Flet's build takes the newest from PyPI each time, so a new version stops
the check until it's been looked at (its advisories, its age, its changes), and then the lines printed here go in the
list. Our own packages aren't listed, the package guard checks those.

Usage (from the repo root, after `flet build ipa`): python3 tools/checkIphonePackages.py apps/diet
"""

import sys
from pathlib import Path

from buildRelease import bundledListText, iphonePackages, packageChanges, readBundledList


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: python3 tools/checkIphonePackages.py <appFolder>")
        return 2
    built = iphonePackages(Path(sys.argv[1]).resolve() / "build")
    changes = packageChanges(readBundledList(kinds=("iphone",)), built)
    if changes:
        print("❌ The iPhone build holds other packages than tools/bundledPackages.txt lists (SR1.8): " + ", ".join(changes)
              + ". Look at each new version first. Once it's fine, these are the list's iphone lines:")
        print(bundledListText(built), end="")
        return 1
    print("✅ The iPhone build holds the listed packages.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
