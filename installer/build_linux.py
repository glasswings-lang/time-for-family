"""Make the Linux copy of the game: one .deb, for Debian, Ubuntu and their kin.

    python3 installer/build_linux.py         (on one of those, with dpkg-deb)

Leaves dist/time-for-family.deb. There's nothing in it but the game: Python and
the window toolkit (wxPython, which draws with GTK 3) are the system's own, and
installing this brings them in. So it's one file for every kind of processor.

Any other Linux: install wxPython from the system's own packages, and run
play.pyw from a copy of the game's folder.
"""

import os
import shutil
import subprocess
import sys

from build_windows import DIST, ROOT, files_to_ship

OUT = DIST / "linux"
HOME = OUT / "usr" / "share" / "time-for-family"

CONTROL = """\
Package: time-for-family
Version: %s
Architecture: all
Maintainer: Glasswings <glasswings-lang@users.noreply.github.com>
Section: games
Priority: optional
Depends: python3 (>= 3.9), python3-wxgtk4.0
Recommends: pipewire-bin | pulseaudio-utils | alsa-utils
Homepage: https://github.com/glasswings-lang/time-for-family
Description: gentle game about caring for creatures, in words
 Care for creatures, build them rooms, give them things, and make new kinds of
 creature by answering questions in plain language. There is a transcript to
 read and a box to type in, and it speaks through the Orca screen reader.
 .
 Play alone, open your park to other people, or join somebody else's.
"""

MENU = """\
[Desktop Entry]
Type=Application
Name=Time for Family
Comment=Care for creatures, in words
Exec=time-for-family
Terminal=false
Categories=Game;
"""


def put(path, words, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(words, encoding="utf-8", newline="\n")
    path.chmod(mode)


def main():
    os.umask(0o022)
    if OUT.exists():
        shutil.rmtree(OUT)
    # NVDA's library is for Windows.
    for f in files_to_ship():
        if not f.startswith("lib/"):
            to = HOME / "game" / f
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / f, to)
    shutil.copyfile(ROOT / "installer" / "open_game.py", HOME / "open_game.py")
    put(OUT / "usr" / "games" / "time-for-family",
        '#!/bin/sh\nexec /usr/bin/python3 /usr/share/time-for-family/open_game.py "$@"\n', 0o755)
    put(OUT / "usr" / "share" / "applications" / "time-for-family.desktop", MENU)
    put(OUT / "usr" / "share" / "doc" / "time-for-family" / "copyright",
        (ROOT / "LICENSE").read_text(encoding="utf-8"))
    # The day of the last change, so a newer one always counts as newer.
    version = subprocess.run(
        ["git", "log", "-1", "--format=%cd", "--date=format:%Y.%m.%d.%H%M"],
        cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()
    put(OUT / "DEBIAN" / "control", CONTROL % version)
    deb = DIST / "time-for-family.deb"
    subprocess.run(["dpkg-deb", "--root-owner-group", "--build", str(OUT),
                    str(deb)], check=True)
    print("Ready: %s" % deb)
    return 0


if __name__ == "__main__":
    sys.exit(main())
