"""Make the Linux copies of the game: three files, for every kind of Linux.

    python3 installer/build_linux.py      (on one with dpkg-deb and rpmbuild)

Leaves in dist/:

    time-for-family.deb              Debian, Ubuntu, Mint and their relatives
    time-for-family.rpm              Fedora, openSUSE and theirs
    time-for-family-linux.tar.gz     any other: Arch, Void, Gentoo...

There's nothing in them but the game: Python and the window toolkit (wxPython,
which draws with GTK 3) are the system's own. The first two bring those in when
they're installed. The third says what to install, if it isn't there. So each is
one file for every kind of processor.
"""

import os
import shutil
import subprocess
import sys
import tarfile

from build_windows import DIST, ROOT, files_to_ship

OUT = DIST / "linux"
HOME = OUT / "usr" / "share" / "time-for-family"
RPM = DIST / "rpm"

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


SPEC = """\
Name: time-for-family
Version: %s
Release: 1
Summary: Gentle game about caring for creatures, in words
License: CC0-1.0
URL: https://github.com/glasswings-lang/time-for-family
BuildArch: noarch
# Fedora's name for the window toolkit, and openSUSE's.
Requires: python3 >= 3.9
Requires: (python3-wxpython4 or python3-wxPython)
Recommends: (pipewire-utils or pipewire-tools or pulseaudio-utils or alsa-utils)
# It's all plain files: nothing in it is a program to be looked into.
AutoReqProv: no
%%global __brp_python_bytecompile %%{nil}

%%description
Care for creatures, build them rooms, give them things, and make new kinds of
creature by answering questions in plain language. There is a transcript to
read and a box to type in, and it speaks through the Orca screen reader.

%%install
cp -a "%s/usr" "%%{buildroot}/usr"

%%files
/usr/bin/time-for-family
/usr/share/time-for-family
/usr/share/applications/time-for-family.desktop
/usr/share/doc/time-for-family
"""

# Opens the game from wherever its folder has been put.
BY_HAND = """\
#!/bin/sh
here=$(dirname "$(readlink -f "$0")")
if ! python3 -c "import wx" 2>/dev/null; then
    echo "Time for Family needs wxPython, which draws its window. To install it:"
    echo "  Arch, Manjaro:  sudo pacman -S python-wxpython"
    echo "  Void:           sudo xbps-install wxPython"
    echo "  Gentoo:         sudo emerge dev-python/wxpython"
    echo "  Alpine:         sudo apk add py3-wxpython"
    echo "Any other: look for wxPython in your system's packages."
    exit 1
fi
exec python3 "$here/open_game.py" "$@"
"""

HOW = """\
Time for Family, for any kind of Linux

If yours is Debian, Ubuntu, Mint, Fedora or openSUSE, there's an easier file for
it on the same page: the one ending in .deb or .rpm.

1. Put this folder wherever you like.
2. In it, run:   ./time-for-family
   If something's missing, it says what to install.

It speaks through Orca. Your parks are kept in ~/.local/share/time-for-family,
not in this folder, so a newer copy can go over this one.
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
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    # Before there's anything in it for one kind of Linux only. Debian keeps
    # games in /usr/games, and nobody else has that where commands are looked for.
    shutil.rmtree(RPM, ignore_errors=True)
    shutil.copytree(OUT, RPM / "tree")
    os.rename(RPM / "tree" / "usr" / "games", RPM / "tree" / "usr" / "bin")

    # The "1:" is for the copies before 1.0, which were numbered by the day:
    # without it 1.0 counts as older than 2026, and won't go over them.
    put(OUT / "DEBIAN" / "control", CONTROL % ("1:" + version))
    subprocess.run(["dpkg-deb", "--root-owner-group", "--build", str(OUT),
                    str(DIST / "time-for-family.deb")], check=True)

    put(RPM / "game.spec", SPEC % (version, RPM / "tree"))
    subprocess.run(["rpmbuild", "-bb", "--quiet", "--define",
                    "_topdir %s" % (RPM / "work"), str(RPM / "game.spec")],
                   check=True)
    made, = (RPM / "work" / "RPMS").rglob("*.rpm")
    shutil.copyfile(made, DIST / "time-for-family.rpm")

    put(HOME / "time-for-family", BY_HAND, 0o755)
    put(HOME / "how to open it.txt", HOW)
    shutil.copyfile(ROOT / "LICENSE", HOME / "LICENSE")
    with tarfile.open(DIST / "time-for-family-linux.tar.gz", "w:gz") as tar:
        tar.add(HOME, "time-for-family")
    print("Ready: .deb, .rpm and .tar.gz in %s" % DIST)
    return 0


if __name__ == "__main__":
    sys.exit(main())
