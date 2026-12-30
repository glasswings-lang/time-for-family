"""Use the Windows copy the way a player does, start to finish.

    python installer/try_it.py

Run build_windows.py first. This installs the real installer into a throwaway
folder, opens the real program, types into it, and uninstalls it. It all happens
on a separate Windows desktop nobody is looking at, so no window can take a
screen reader away from what it's reading, and it starts with every key up: a
new window copies which keys are down on the REAL keyboard, and one opened while
somebody held Ctrl went on thinking so, and ignored Enter. If that desktop can't be made it
stops, rather than doing it on yours. Speech and sound are recorded instead of
played, and hosting answers this computer only, so Windows doesn't ask about it.

Not one of the dev/ smokes: it needs a build, and those have to run without one.
"""

import ctypes
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes as w
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
u = ctypes.WinDLL("user32", use_last_error=True)
k = ctypes.WinDLL("kernel32", use_last_error=True)
DESK = "tff-try-%d" % os.getpid()
u.CreateDesktopW.restype = w.HANDLE
u.CreateDesktopW.argtypes = [w.LPCWSTR, w.LPCWSTR, ctypes.c_void_p, w.DWORD,
                             w.DWORD, ctypes.c_void_p]
u.EnumDesktopWindows.argtypes = [w.HANDLE, ctypes.c_void_p, w.LPARAM]
u.EnumChildWindows.argtypes = [w.HWND, ctypes.c_void_p, w.LPARAM]
u.SendMessageTimeoutW.argtypes = [w.HWND, w.UINT, w.WPARAM, ctypes.c_void_p,
                                  w.UINT, w.UINT, ctypes.c_void_p]
u.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
EACH = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
desk = u.CreateDesktopW(DESK, None, None, 0, 0x10000000, None)
if not desk:
    sys.exit("REFUSED: couldn't make a separate desktop to do this on.")


class Startup(ctypes.Structure):
    _fields_ = [("cb", w.DWORD), ("r1", w.LPWSTR), ("lpDesktop", w.LPWSTR),
                ("title", w.LPWSTR), ("nums", w.DWORD * 8), ("show", w.WORD),
                ("cb2", w.WORD), ("r2", ctypes.c_void_p), ("i", w.HANDLE),
                ("o", w.HANDLE), ("e", w.HANDLE)]


class Proc(ctypes.Structure):
    _fields_ = [("h", w.HANDLE), ("t", w.HANDLE), ("pid", w.DWORD),
                ("tid", w.DWORD)]


def start(cmd):
    s, p = Startup(), Proc()
    s.cb, s.lpDesktop = ctypes.sizeof(s), DESK
    if not k.CreateProcessW(None, ctypes.create_unicode_buffer(cmd), None, None,
                            False, 0, None, None, ctypes.byref(s),
                            ctypes.byref(p)):
        raise ctypes.WinError(ctypes.get_last_error())
    return p


def finished(p, seconds):
    if k.WaitForSingleObject(w.HANDLE(p.h), int(seconds * 1000)) != 0:
        return None
    code = w.DWORD()
    k.GetExitCodeProcess(w.HANDLE(p.h), ctypes.byref(code))
    return code.value


def send(hwnd, msg, wp=0, lp=None, ms=20000):
    out = ctypes.c_size_t()
    u.SendMessageTimeoutW(hwnd, msg, wp, lp, 2, ms, ctypes.byref(out))
    return out.value


def text(hwnd):
    n = send(hwnd, 0x0E)
    buf = ctypes.create_unicode_buffer(n + 2)
    send(hwnd, 0x0D, n + 1, buf)
    return buf.value


def cls(hwnd):
    b = ctypes.create_unicode_buffer(80)
    u.GetClassNameW(hwnd, b, 80)
    return b.value


def windows(pid):
    got = []

    def one(h, _):
        owner = w.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(owner))
        if (pid is None or owner.value == pid) and u.IsWindowVisible(h):
            got.append(h)
        return True
    u.EnumDesktopWindows(desk, EACH(one), 0)
    return got


def inside(hwnd):
    got = []

    def one(h, _):
        got.append(h)
        return True
    u.EnumChildWindows(hwnd, EACH(one), 0)
    return got


def until(fn, seconds, what):
    end = time.time() + seconds
    while time.time() < end:
        got = fn()
        if got:
            return got
        time.sleep(0.15)
    raise AssertionError("waited %ds for %s" % (seconds, what))


class Player:
    """One opening of the program, driven through its own window."""

    def __init__(self, home, mode=None, **boxes):
        """No `mode`: it should go straight in, and ask nothing."""
        self.p = start('"%s"' % (home / "Time for Family.exe"))
        try:
            self._come_in(mode, boxes)
        except BaseException:
            self.kill()              # nobody can see it to close it
            raise

    def _come_in(self, mode, boxes):
        if mode:
            self._answer(mode, boxes)
        self.win = until(lambda: [h for h in windows(self.p.pid)
                                  if "Console" in text(h)], 40,
                         "the game window")[0]
        try:
            until(lambda: len(self.said()) > 30, 40, "the park to say something")
        except AssertionError as exc:
            raise AssertionError("%s; windows: %s" % (exc, [
                (text(h), [(cls(c), text(c)[:200]) for c in inside(h)])
                for h in windows(self.p.pid)])) from None

    def _answer(self, mode, boxes):
        first = until(lambda: [h for h in windows(self.p.pid)
                               if "Time for Family" in text(h)], 40,
                      "the opening window")[0]
        kids = inside(first)
        send(next(h for h in kids if cls(h) == "Button"
                  and mode in text(h).replace("&", "")), 0xF5)
        label = ""
        for h in kids:
            if cls(h) == "Static":
                label = text(h).replace("&", "")
            elif cls(h) == "Edit":
                for key, val in boxes.items():
                    if label.lower().startswith(key.replace("_", " ")):
                        send(h, 0x0C, 0, ctypes.c_wchar_p(val))
                label = ""
        u.PostMessageW(next(h for h in kids if text(h) == "&Play"), 0xF5, 0, 0)

    def edits(self):
        return [h for h in inside(self.win) if "edit" in cls(h).lower()]

    def said(self):
        return max((text(h) for h in self.edits()), key=len, default="")

    def type(self, line, wait_for):
        before = len(self.said())
        box = min(self.edits(), key=lambda h: len(text(h)))
        send(box, 0x0C, 0, ctypes.c_wchar_p(line))
        u.PostMessageW(box, 0x100, 13, 1)
        try:
            return until(lambda: wait_for.lower() in self.said()[before:]
                         .lower().replace("> " + line.lower(), "")
                         and self.said()[before:], 40, repr(wait_for))
        except AssertionError as exc:
            raise AssertionError("%s after typing %r; still in the box: %r; "
                                 "it says: %s" % (exc, line, text(box),
                                                  self.said()[-300:])) from None

    def close(self):
        u.PostMessageW(self.win, 0x10, 0, 0)
        return finished(self.p, 20)

    def kill(self):
        k.TerminateProcess(w.HANDLE(self.p.h), 9)


def a_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


QUIET = '''

# --- added by installer/try_it.py, in its throwaway copy only ---
import faulthandler
import os
faulthandler.dump_traceback_later(
    30, file=open(PROJECT_DIR / ("waiting-%d.txt" % os.getpid()), "w"))


def _keys_up():
    ctypes.windll.user32.SetKeyboardState((ctypes.c_ubyte * 256)())


_keys_up()


def play_sound(name):
    with open(PROJECT_DIR / "heard.txt", "a", encoding="utf-8") as fh:
        fh.write("sound %s %s\\n" % (name, wx.adv.Sound(
            str(SOUNDS_DIR / (name + ".wav"))).IsOk()))


def nvda_speak(text):
    _keys_up()
    _nvda().nvdaController_testIfRunning()
    with open(PROJECT_DIR / "heard.txt", "a", encoding="utf-8") as fh:
        fh.write("speech %s %d\\n" % (_nvda() is not None, len(text)))
    return True
'''


def alone(home):
    me = Player(home, "Just me", your_name="Quill")
    try:
        me.type("dig 300", "found")
        me.type("build indoor", "indoor")
        me.type("adopt cat", "welcom")
        me.type("teach zzfuss = pet", "zzfuss")
        assert me.close() == 0, "it didn't close cleanly"
        me = Player(home)
        assert "empty and waiting" not in me.said(), me.said()[:300]
        me.type("look", "cat")
        heard = (home / "game" / "heard.txt").read_text(encoding="utf-8")
        assert "speech True" in heard, "NVDA's file didn't load: " + heard[:200]
        assert "speech False" not in heard
        assert " False" not in heard, "a sound didn't load: " + heard[:300]
        parks = list((home / "game" / "user_data").glob("server_park.json"))
        assert parks, "no park was saved"
        assert '"cat"' in parks[0].read_text(encoding="utf-8"), "no cat in the save"
        assert me.close() == 0
        return "opened, adopted, closed, came back: still there; %d sounds, %d spoken" % (
            heard.count("sound "), heard.count("speech "))
    finally:
        me.kill()


def together(home, guest):
    port = str(a_port())
    owner = Player(home, "Host and play", password="latchkey", port=port,
                   your_name="Quill")
    visitor = None
    try:
        assert port in owner.said(), "it didn't say where to join"
        visitor = Player(guest, "Join", address="127.0.0.1:" + port,
                         password="latchkey", your_name="Bramble")
        visitor.type("adopt dog", "dog")
        until(lambda: "bramble" in owner.said().lower(), 15,
              "the host to hear what the visitor did")
        assert visitor.close() == 0
        # A new copy of the game, on the same person's computer.
        new = guest.with_name("guest-new")
        shutil.copytree(guest, new)
        shutil.rmtree(new / "game" / "user_data")
        visitor = Player(new)
        visitor.type("dig", "dug")
        until(lambda: owner.said().lower().count("bramble") > 1, 15,
              "the host to hear who came back")
        assert visitor.close() == 0 and owner.close() == 0
        return ("one hosted, one joined, the host heard it happen, and a new "
                "copy went straight back in")
    finally:
        owner.kill()
        if visitor:
            visitor.kill()


def updated(home, top):
    """The game gets a newer version of itself, and comes back as that one."""
    # The newer one: this same game, made quiet and calling itself 99.0.0.
    # Only here, never released: the tag has to match VERSION.
    from build_windows import OUT, inno
    new = top / "next"
    shutil.copytree(OUT, new)
    (new / "game" / "VERSION").write_text("99.0.0\n", encoding="utf-8")
    sound = new / "game" / "tff_sound.py"
    sound.write_text(sound.read_text(encoding="utf-8") + QUIET, encoding="utf-8")
    subprocess.run([str(inno()), "/Qp", "/DGuid=" + GUID, "/DTitle=" + TITLE,
                    "/DFrom=" + str(new), "/O" + str(top), "/Fnext-setup",
                    str(ROOT / "installer" / "time-for-family.iss")], check=True)
    setup = (top / "next-setup.exe").read_bytes()

    class GitHub(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            said = setup if self.path.endswith(".exe") else json.dumps({
                "tag_name": "v99.0.0", "assets": [{
                    "name": "Time-for-Family-Setup.exe",
                    "digest": "sha256:" + hashlib.sha256(setup).hexdigest(),
                    "browser_download_url": there + "/setup.exe"}]}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(said)))
            self.end_headers()
            self.wfile.write(said)

    hub = ThreadingHTTPServer(("127.0.0.1", 0), GitHub)
    threading.Thread(target=hub.serve_forever, daemon=True).start()
    there = "http://127.0.0.1:%d/release" % hub.server_port
    # The new one isn't edited after it's installed, so the pretend player's own
    # folder is said this way.
    os.environ.update(TFF_RELEASES=there, APPDATA=str(top / "roaming"))
    sound = home / "game" / "tff_sound.py"
    sound.write_text(sound.read_text(encoding="utf-8") + QUIET, encoding="utf-8")
    me, pid = Player(home, "Just me", your_name="Quill"), 0
    try:
        me.type("dig 300", "found")
        me.type("build indoor", "indoor")
        me.type("adopt cat", "welcom")
        assert "99.0.0" in me.said(), "it never said there was a newer one"
        box = min(me.edits(), key=lambda h: len(text(h)))
        send(box, 0x0C, 0, ctypes.c_wchar_p("update"))
        u.PostMessageW(box, 0x100, 13, 1)
        ask = until(lambda: [h for h in windows(me.p.pid) if cls(h) == "#32770"],
                    30, "it to ask")[0]
        # The question itself is drawn, not a control: dev/update_smoke.py has it.
        yes = next(h for h in inside(ask) if text(h) == "&Yes")
        u.PostMessageW(yes, 0xF5, 0, 0)
        assert finished(me.p, 90) is not None, "it didn't close for the update"
        win = until(lambda: [h for h in windows(None) if "Console" in text(h)],
                    120, "the game to open again")[0]
        owner = w.DWORD()
        u.GetWindowThreadProcessId(win, ctypes.byref(owner))
        pid = owner.value
        now = (home / "game" / "VERSION").read_text().strip()
        assert now == "99.0.0", "it opened again as the old one, %s" % now
        me.win = win
        me.type("look", "cat")
        u.PostMessageW(win, 0x10, 0, 0)
        until(lambda: not windows(pid), 20, "it to close")
        return "it asked, got the new one, and opened again with the cat still there"
    finally:
        me.kill()
        if pid:
            subprocess.run(["taskkill", "/F", "/PID", str(pid)],
                           capture_output=True)
        hub.shutdown()


GUID = "0F2A7C44-9B1D-4C55-8E0A-TRYINGITOUT1"
TITLE = "Time for Family (trying it out)"


def main():
    # The other pretend players hear of no newer one, whatever's been released.
    os.environ["TFF_RELEASES"] = "http://127.0.0.1:1"
    top = Path(tempfile.mkdtemp(prefix="tff-try-"))
    home = top / "installed"
    # The same installer, under another name: see time-for-family.iss.
    from build_windows import inno
    subprocess.run([str(inno()), "/Qp", "/DGuid=" + GUID,
                    "/DTitle=" + TITLE, "/O" + str(top),
                    "/Ftry-setup", str(ROOT / "installer" / "time-for-family.iss")],
                   check=True)
    global SETUP
    SETUP = top / "try-setup.exe"
    p = start('"%s" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /TASKS="" /DIR="%s"'
              % (SETUP, home))
    assert finished(p, 120) == 0, "the installer didn't finish"
    print("  PASS  installed", flush=True)
    failed = []
    try:
        assert not (home / "game" / "user_data").exists(), "it came with a park in it"
        sound = home / "game" / "tff_sound.py"
        whole = sound.read_text(encoding="utf-8")
        launch = home / "game" / "play.pyw"
        door = launch.read_text(encoding="utf-8")
        assert 'host="0.0.0.0"' in door
        # Each pretend player's own folder, never the real one.
        mine = 'os.environ.get("APPDATA")'
        assert door.count(mine) == 1
        door = door.replace(mine, 'str(Path(__file__).parents[1] / "you")')
        for f, s in ((sound, whole + QUIET),
                     (launch, door.replace('host="0.0.0.0"', 'host="127.0.0.1"'))):
            f.write_text(s, encoding="utf-8")
        copies = [top / n for n in ("alone", "host", "guest", "broken")]
        for c in copies:
            shutil.copytree(home, c)

        def broken(where):
            (where / "game" / "tff_play.py").unlink()
            p = start('"%s"' % (where / "Time for Family.exe"))
            words = until(lambda: " ".join(
                text(h) for win in windows(p.pid) for h in inside(win)
                if text(h)), 40, "it to say why")
            k.TerminateProcess(w.HANDLE(p.h), 9)
            assert "tff_play" in words, words
            return "a damaged copy says why it won't open"

        with ThreadPoolExecutor(3) as pool:
            jobs = {"alone": pool.submit(alone, copies[0]),
                    "together": pool.submit(together, copies[1], copies[2]),
                    "broken": pool.submit(broken, copies[3])}
            for name, job in jobs.items():
                try:
                    print("  PASS  %s: %s" % (name, job.result()), flush=True)
                except Exception as exc:
                    failed.append(name)
                    print("  FAIL  %s: %s: %s" % (name, type(exc).__name__, exc),
                          flush=True)
                    # Where each one had got to, half a minute in.
                    for note in top.glob("*/game/waiting-*.txt"):
                        print("%s\n%s" % (note.parts[-3], note.read_text()))
        mine = home / "game" / "user_data" / "server_park.json"
        mine.parent.mkdir()
        mine.write_text(json.dumps({"a": "park"}), encoding="utf-8")
        again = start('"%s" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /TASKS="" '
                      '/DIR="%s"' % (SETUP, home))
        ok = finished(again, 120) == 0 and mine.exists()
        print("  %s  installing over it leaves the park alone"
              % ("PASS" if ok else "FAIL"))
        ok or failed.append("over")
        shutil.rmtree(mine.parent)
        try:
            print("  PASS  updated: %s" % updated(home, top), flush=True)
        except Exception as exc:
            failed.append("updated")
            print("  FAIL  updated: %s: %s" % (type(exc).__name__, exc))
    finally:
        start('"%s" /VERYSILENT /SUPPRESSMSGBOXES /NORESTART'
              % (home / "unins000.exe"))
        try:
            until(lambda: not (home / "Time for Family.exe").exists(), 60,
                  "the uninstaller")
            ok = mine.exists()
        except (AssertionError, UnboundLocalError):
            ok = False
        print("  %s  uninstalling takes the program and leaves the park"
              % ("PASS" if ok else "FAIL"))
        ok or failed.append("uninstall")
        time.sleep(1)
        shutil.rmtree(top, ignore_errors=True)
    print("FAILED: " + ", ".join(failed) if failed else "All of it works.")
    return bool(failed)


if __name__ == "__main__":
    sys.exit(main())
