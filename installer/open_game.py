"""What "Time for Family" does when you open it: runs the game packed beside it.

The program itself is only Python and the window toolkit. The game is NOT packed
inside that: it's the ordinary files, in a folder called `game`, run from there.
Nothing in the game has to know whether it was opened this way or by
double-clicking play.pyw.

On Windows that folder is next to the .exe, and parks and word files live in it,
where docs/MODDING.md says they are. A Mac program may not write inside itself,
and updating one replaces all of it, parks included. So there they live in the
player's own Library, under Application Support/Time for Family.

On Linux there's no packed program, only this file: Python and the window toolkit
come from the system. The game is installed for everybody on the computer and
nobody may write to it, so parks are in ~/.local/share/time-for-family.

If it can't open, it says why in a window. A program with no window that stops
quietly is a double-click that does nothing, which tells a player nothing at all.
"""

import importlib.machinery
import os
import subprocess
import sys
import traceback

MAC = sys.platform == "darwin"
LINUX = sys.platform.startswith("linux")
BESIDE = os.path.dirname(os.path.abspath(
    sys.executable if getattr(sys, "frozen", False) else __file__))
if MAC:
    GAME = os.path.join(os.path.dirname(BESIDE), "Resources", "game")
    KEEP = os.path.expanduser("~/Library/Application Support/Time for Family")
else:
    GAME = os.path.join(BESIDE, "game")
    KEEP = BESIDE
    if LINUX:
        KEEP = os.path.join(os.environ.get("XDG_DATA_HOME") or
                            os.path.expanduser("~/.local/share"),
                            "time-for-family")


def _get_ready():
    # So the game knows it can be updated, and how: see tff_update.py.
    os.environ["TFF_INSTALLED"] = "mac" if MAC else "linux" if LINUX else "windows"
    if MAC or LINUX:
        os.makedirs(KEEP, exist_ok=True)
        os.environ.setdefault("TFF_USER_DATA", KEEP)
        sys.dont_write_bytecode = True
        # play.pyw is a name only Windows' Python knows to look for.
        importlib.machinery.SOURCE_SUFFIXES.append(".pyw")
    if MAC:
        # The Mac's own list of who to trust, or no https park can be joined:
        # the Python in here was built elsewhere and looks for one that isn't.
        os.environ.setdefault("SSL_CERT_FILE", "/etc/ssl/cert.pem")
    sys.path.insert(0, GAME)
    os.chdir(GAME)


def _say_why():
    why = traceback.format_exc()
    note = os.path.join(KEEP, "why it did not open.txt")
    try:
        with open(note, "w", encoding="utf-8") as fh:
            fh.write(why)
        where = "\n\nThe details are in this file:\n" + note
    except OSError:
        where = "\n\n" + why
    said = "%s%s" % (why.strip().splitlines()[-1], where)
    if MAC:
        subprocess.run(["osascript", "-e", "on run a", "-e",
                        'display alert "Time for Family couldn\'t open" '
                        "message (item 1 of a)", "-e", "end run", said])
        return
    if LINUX:
        print(said, file=sys.stderr)
        import wx
        _app = wx.App(False)
        wx.MessageBox(said, "Time for Family couldn't open")
        return
    import ctypes
    ctypes.windll.user32.MessageBoxW(
        None, "Time for Family couldn't open.\n\n" + said, "Time for Family",
        0x10)


def main():
    try:
        _get_ready()
        if "--check" in sys.argv:
            return _check()
        import play
        return play.main()
    except Exception:
        _say_why()
        return 1


def _check():
    """Everything short of opening a window, for a computer nobody is logged in
    at. installer/build_mac.py runs it on what it made."""
    import urllib.request
    import AppKit
    import objc  # noqa: F401
    import play  # noqa: F401  (the whole window side, imported for real)
    import tff_client
    import tff_engine
    import tff_sound
    for name in ("NSAccessibilityPostNotificationWithUserInfo",
                 "NSAccessibilityAnnouncementRequestedNotification",
                 "NSAccessibilityAnnouncementKey", "NSAccessibilityPriorityKey",
                 "NSAccessibilityPriorityHigh"):
        getattr(AppKit, name)
    tff_engine.ensure_user_data_dir()
    tff_engine.load_types()
    tff_engine.load_text_assets()
    park = tff_client.LocalBackend(str(play.DEFAULT_PARK), "Quill")
    park.command("dig 300")
    park.command("build indoor")
    print(park.command("adopt cat").splitlines()[0])
    print("parks are kept in: %s" % play.DEFAULT_PARK.parent)
    print("sounds are here: %s" % (tff_sound.SOUNDS_DIR / "care.wav").is_file())
    with urllib.request.urlopen("https://www.python.org/", timeout=20) as page:
        print("secure addresses: %s" % page.status)
    print("CHECKED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
