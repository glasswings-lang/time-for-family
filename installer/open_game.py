"""What "Time for Family.exe" does: open the game that sits in the folder beside it.

The .exe is only Python and the window toolkit. The game itself is NOT packed
inside: it's the ordinary files, in a folder called `game` next to the .exe, run
from there. So the word files, sounds and parks are where docs/MODDING.md says
they are, the game's own idea of "my folder" is a real folder it can write to,
and nothing in the game has to know whether it was opened this way or by
double-clicking play.pyw.

If it can't open, it says why in a window. A program with no window that stops
quietly is a double-click that does nothing, which tells a player nothing at all.
"""

import os
import sys
import traceback

if getattr(sys, "frozen", False):
    BESIDE = os.path.dirname(os.path.abspath(sys.executable))
else:
    BESIDE = os.path.dirname(os.path.abspath(__file__))
GAME = os.path.join(BESIDE, "game")


def _say_why():
    why = traceback.format_exc()
    note = os.path.join(BESIDE, "why it did not open.txt")
    try:
        with open(note, "w", encoding="utf-8") as fh:
            fh.write(why)
        where = "\n\nThe details are in this file:\n" + note
    except OSError:
        where = "\n\n" + why
    import ctypes
    ctypes.windll.user32.MessageBoxW(
        None, "Time for Family couldn't open.\n\n%s%s"
        % (why.strip().splitlines()[-1], where), "Time for Family", 0x10)


def main():
    try:
        sys.path.insert(0, GAME)
        os.chdir(GAME)
        import play
        return play.main()
    except Exception:
        _say_why()
        return 1


if __name__ == "__main__":
    sys.exit(main())
