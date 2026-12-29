"""Make the Mac copy of the game: an app in a .zip, no Python needed.

    python installer/build_mac.py            (on a Mac)

Needs PyInstaller, wxPython and pyobjc-framework-Cocoa. Use a Python that wasn't
made for this one Mac: Homebrew's only runs on the version of macOS it was built
on, and so would the app. `uv python install 3.12` gives one that goes back to
macOS 11.

Leaves dist/Time-for-Family-Mac.zip. It works on whichever kind of Mac made it:
one made on an Apple chip won't open on an Intel Mac.

It isn't signed by a registered developer, so a Mac asks about it the first time.
"""

import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from build_windows import (DIST, NAME, ROOT, files_to_ship, licences, modules_needed,
                           pack)

APP = DIST / (NAME + ".app")
ZIP = DIST / "Time-for-Family-Mac.zip"


def main():
    # NVDA's library is for Windows.
    files = [f for f in files_to_ship() if not f.startswith("lib/")]
    pack(files, ["--osx-bundle-identifier", "lang.glasswings.time-for-family"])
    inside = APP / "Contents" / "Resources"
    for f in files:
        to = inside / "game" / f
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / f, to)
    licences(inside / "licenses")
    facts = APP / "Contents" / "Info.plist"
    said = plistlib.loads(facts.read_bytes())
    said["CFBundleShortVersionString"] = said["CFBundleVersion"] = (
        ROOT / "VERSION").read_text(encoding="utf-8").strip()
    facts.write_bytes(plistlib.dumps(said))
    # Adding files undoes the seal PyInstaller put on it, and an Apple-chip Mac
    # won't open an app whose seal is broken. "-" is a seal with no name on it.
    subprocess.run(["codesign", "--force", "--deep", "-s", "-", str(APP)],
                   check=True)
    subprocess.run(["codesign", "--verify", "--deep", "--strict", str(APP)],
                   check=True)

    # Try the real thing, with somewhere throwaway to keep its park.
    with tempfile.TemporaryDirectory() as keep:
        said = subprocess.run([str(APP / "Contents" / "MacOS" / NAME), "--check"],
                              env=dict(os.environ, TFF_USER_DATA=keep),
                              capture_output=True, text=True, timeout=120)
    print(said.stdout + said.stderr)
    if "CHECKED" not in said.stdout:
        return 1
    # And that using it changed nothing inside it.
    subprocess.run(["codesign", "--verify", "--deep", "--strict", str(APP)],
                   check=True)
    ZIP.unlink(missing_ok=True)
    subprocess.run(["ditto", "-c", "-k", "--keepParent", str(APP), str(ZIP)],
                   check=True)
    print("Ready: %s" % ZIP)
    return 0


if __name__ == "__main__":
    sys.exit(main())
