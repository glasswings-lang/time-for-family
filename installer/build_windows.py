"""Make the Windows copy of the game: one installer, no Python needed.

    python installer/build_windows.py

Needs PyInstaller, wxPython and Inno Setup 6. Leaves, in dist/ (never committed):

    Time for Family/               the game, ready to open where it is
    Time-for-Family-Setup.exe      the same thing, as an installer

Only files git knows about are copied, so a park, a password list or a private
note sitting in this folder can't travel with it.
"""

import ast
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
OUT = DIST / "Time for Family"
NAME = "Time for Family"

# What a player has no use for.
STAYS_HOME = ("dev/", "deploy/", "githooks/", "installer/", "docs/design/",
              ".gitignore", ".github/", "CLAUDE.md", "CONTRIBUTING.md", "play.bat",
              "docs/forbidden-strings.example.txt", "docs/TESTING.md",
              "docs/CONVENTIONS.md")


def files_to_ship():
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, check=True,
                         capture_output=True).stdout.decode("utf-8")
    return [f for f in out.split("\0")
            if f and not f.startswith(STAYS_HOME) and not f.endswith(".bak")]


def game_modules(files):
    return {Path(f).stem for f in files if f.endswith((".py", ".pyw"))}


def modules_needed(files):
    """Everything the game imports that isn't the game. The packer can't see it
    for itself, because the game's files aren't inside what it packs."""
    ours = game_modules(files)
    want = {"ssl"}
    for f in files:
        if not f.endswith((".py", ".pyw")):
            continue
        for node in ast.walk(ast.parse((ROOT / f).read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                want.update(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                want.add(node.module)
    # What only the other kind of computer has: tff_lock and tff_sound each use
    # whichever is there.
    elsewhere = ("msvcrt",) if sys.platform == "darwin" else (
        "fcntl", "AppKit", "objc")
    return sorted(m for m in want
                  if m.split(".")[0] not in ours and m not in elsewhere)


def pack(files, more=()):
    """Python and the window toolkit, made into one program."""
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
           "--onedir", "--windowed", "--noupx", "--log-level", "WARN",
           "--name", NAME, "--distpath", str(DIST),
           "--workpath", str(ROOT / "build"), "--specpath", str(ROOT / "build"),
           *more]
    for m in modules_needed(files):
        cmd += ["--hidden-import", m]
    # Left to itself it packs a second copy of the game inside the program, and
    # that one runs instead of the files beside it.
    for m in sorted(game_modules(files)):
        cmd += ["--exclude-module", m]
    subprocess.run(cmd + [str(ROOT / "installer" / "open_game.py")],
                   check=True, cwd=ROOT / "installer")


def licences(to):
    """Python and wxPython ask that their licences travel with them."""
    import sysconfig
    import wx
    to.mkdir(parents=True)
    for f in (Path(sys.base_prefix) / "LICENSE.txt",
              Path(sysconfig.get_path("stdlib")) / "LICENSE.txt"):
        if f.is_file():
            shutil.copyfile(f, to / "Python.txt")
    for f in Path(wx.__file__).parent.parent.glob("wxpython-*.dist-info/**/*"):
        if f.is_file() and "licen" in str(f.relative_to(f.parents[1])).lower():
            shutil.copyfile(f, to / ("wxPython-" + f.name))


def inno():
    for base in (os.environ.get("LOCALAPPDATA", "") + r"\Programs",
                 os.environ.get("ProgramFiles(x86)", ""),
                 os.environ.get("ProgramFiles", "")):
        exe = Path(base) / "Inno Setup 6" / "ISCC.exe"
        if exe.is_file():
            return exe
    return None


def main():
    files = files_to_ship()
    if OUT.exists():
        shutil.rmtree(OUT)
    pack(files)
    for f in files:
        to = OUT / "game" / f
        to.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / f, to)
    licences(OUT / "licenses")
    print("Ready to open: %s" % OUT)

    iscc = inno()
    if iscc is None:
        print("No installer made: Inno Setup 6 isn't on this computer.")
        return 1
    subprocess.run([str(iscc), "/Qp",
                    str(ROOT / "installer" / "time-for-family.iss")], check=True)
    print("Installer: %s" % (DIST / "Time-for-Family-Setup.exe"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
