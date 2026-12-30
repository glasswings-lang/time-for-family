"""A newer version of the game: finding out there is one, and getting it.

The keeper, 30 Dec 2026: "We need an updater, as well my god. hk has one."

An installed copy looks at the game's releases on GitHub each time it opens, and
once a day while it stays open. If there's a newer one it says so once, at the
end of something it was saying anyway, because speaking by itself would cut the
park off. Nothing is fetched until the player types "update" or presses the
button, and then says yes. On Windows that gets the installer, makes sure it's
the very file that was released, runs it, and the game opens again. A Mac and
Linux don't let a program replace itself that simply, so there it opens the page.

A copy that isn't installed (one run from its source) never looks by itself.
"""

import hashlib
import json
import os
import subprocess
import tempfile
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

import tff_engine as E
from tff_announcements import format_announcement as _line

HOME = "https://github.com/glasswings-lang/time-for-family/releases/"
LATEST = ("https://api.github.com/repos/glasswings-lang/time-for-family/"
          "releases/latest")
INSTALLER = "Time-for-Family-Setup.exe"
MOST_BYTES = 200_000_000
A_DAY = 24 * 60 * 60


def version():
    try:
        return (Path(__file__).parent / "VERSION").read_text(
            encoding="utf-8").strip()
    except OSError:
        return "unknown"


def _numbers(said):
    return [int(n) if n.isdigit() else 0
            for n in said.strip().lstrip("v").split(".")]


def newer(a, b):
    """Is `a` a later version than `b`? 1.0.10 is later than 1.0.9."""
    return _numbers(a) > _numbers(b)


def installed():
    """'windows', 'mac' or 'linux' for an installed copy (installer/open_game.py
    says so), or nothing."""
    return os.environ.get("TFF_INSTALLED", "")


def _open(url):
    return urllib.request.urlopen(urllib.request.Request(
        url, headers={"User-Agent": "time-for-family"}), timeout=20)


def latest():
    """(its version, {file: (address, sha256)})."""
    # installer/try_it.py has a pretend release of its own.
    with _open(os.environ.get("TFF_RELEASES", LATEST)) as answer:
        said = json.load(answer)
    return said["tag_name"].lstrip("v"), {
        a["name"]: (a["browser_download_url"], a.get("digest") or "")
        for a in said.get("assets", [])}


def fetch(address, digest):
    """The installer, once it's proved to be the one that was released."""
    if not address.startswith(os.environ.get("TFF_RELEASES", HOME)):
        raise ValueError("that isn't where the game is released")
    path = Path(tempfile.mkdtemp(prefix="time-for-family-")) / INSTALLER
    seen, size = hashlib.sha256(), 0
    with _open(address) as come, open(path, "wb") as out:
        while block := come.read(1 << 16):
            size += len(block)
            if size > MOST_BYTES:
                raise ValueError("far too big to be the game")
            seen.update(block)
            out.write(block)
    if digest != "sha256:" + seen.hexdigest():
        path.unlink()
        raise ValueError("it isn't the file that was released")
    return path


class Updater:
    """`tell(words)` says something in the window, `ask(words)` is whether they
    said yes, and `close()` shuts it. All called from another thread."""

    def __init__(self, tell, ask, close):
        self.tell, self.ask, self.close = tell, ask, close
        self._waiting, self._busy = "", False
        self._never = E.USER_DATA_DIR / "no update checks.txt"

    def look(self):
        """Opening the game: is there a newer one?"""
        if installed() and not self._never.exists():
            threading.Thread(target=self._look, daemon=True).start()

    def _look(self):
        """Now, and once a day after that, for a window that's never closed.
        Each newer one is only told about once."""
        told = version()
        while not self._never.exists():
            try:
                new = latest()[0]
                if newer(new, told):
                    told = new
                    self._waiting = "\n\n" + _line("update_there", new=new,
                                                   old=version())
            except (OSError, ValueError, KeyError):
                pass                        # no internet is no news
            time.sleep(A_DAY)

    def news(self):
        """What there is to add to the next thing said: once, and mostly ""."""
        said, self._waiting = self._waiting, ""
        return said

    def take(self, text):
        """True if this line was about updating, and so isn't for the park.
        'update cat' is: there it means edit."""
        low = " ".join(text.lower().split()).strip(" .!?")
        if low not in ("update", "update off", "update on"):
            return False
        if low == "update on":
            self._never.unlink(missing_ok=True)
        elif low == "update off":
            self._never.parent.mkdir(parents=True, exist_ok=True)
            self._never.write_text("Delete this, or type update on.\n",
                                   encoding="utf-8")
        if low != "update":
            self.tell(_line(low.replace(" ", "_")))
        elif not self._busy:
            self._busy = True
            threading.Thread(target=self._get, daemon=True).start()
        return True

    def _get(self):
        self._waiting = ""
        try:
            new, files = latest()
            if not newer(new, version()):
                self.tell(_line("update_none", old=version()))
            elif not self.ask(_line("update_ask" if installed() == "windows"
                                    else "update_ask_page", new=new,
                                    old=version())):
                self.tell(_line("update_not_now"))
            elif installed() != "windows":
                webbrowser.open(HOME + "latest")
                self.tell(_line("update_page"))
            else:
                self.tell(_line("update_getting", new=new))
                setup = fetch(*files[INSTALLER])
                self.tell(_line("update_closing"))
                subprocess.Popen([str(setup), "/SILENT", "/SUPPRESSMSGBOXES",
                                  "/NORESTART", "/REOPEN=yes"])
                self.close()
        except (OSError, ValueError, KeyError):
            self.tell(_line("update_failed"))
        finally:
            self._busy = False
