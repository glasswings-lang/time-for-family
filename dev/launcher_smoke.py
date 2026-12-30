"""Launcher smoke test: the mode picker builds, and each mode shows the right
fields and nothing else.

The launcher is the only way in now, so if it doesn't build there is no game.
And the field-hiding is not cosmetic: a control left on screen for a mode it
doesn't apply to is a field a screen-reader user tabs into and has to work out
the irrelevance of. "Password" showing up in Just-me mode is a bug you can't
see in a screenshot.

Also checks hosting is wired to the real server API without starting one.

Run from project root:   python dev/launcher_smoke.py

Never touches the real launcher settings (they're redirected to a temp file)
and never opens a port.
Exit 0 = the launcher builds and each mode is right.
"""

import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Never touch the real player's user_data -- see dev/_sandbox.py.
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import wx
_sandbox.quiet_windows()   # no window on the user's desktop

import tff_engine

_failures = []


def check(cond, label):
    print(("  PASS  " if cond else "  FAIL  ") + label)
    if not cond:
        _failures.append(label)


import play                                            # noqa: E402

# Never read or write the real user_data/launcher.json.
play.SETTINGS = pathlib.Path(tempfile.mkdtemp()) / "you" / "launcher.json"
play.SETTINGS.parent.mkdir()
play.BEFORE = play.SETTINGS.parent.parent / "in-the-game" / "launcher.json"
play.BEFORE.parent.mkdir()

tff_engine.ensure_user_data_dir()
tff_engine.load_types()
tff_engine.load_text_assets()

app = wx.App(False)
dlg = play.LauncherDialog()
check(True, "the launcher dialog builds")

# It opens on a box that's there. Joining hides the park file, and that's where
# it used to put you.
landed = []
wx.Window.SetFocus = lambda self: landed.append(self)
play.SETTINGS.write_text('{"mode": "join"}', encoding="utf-8")
joining = play.LauncherDialog()
check(landed[-1:] == [joining.addr] and joining.addr.IsShown(),
      "remembering 'join', it opens on the address")
joining.Destroy()
play.SETTINGS.unlink()
wx.Window.SetFocus = lambda self: None

# One letter, one thing. Alt+P was both the park file and Play, so it landed on
# the park file and nothing played (29 Dec 2026).
import re                                              # noqa: E402
letters = [m.group(1).lower() for c in dlg.panel.GetChildren()
           if not isinstance(c, wx.TextCtrl)
           for m in [re.search(r"&(\w)", c.GetLabel())] if m]
check(len(letters) >= 10 and len(set(letters)) == len(letters),
      "no two things answer to the same Alt key %s" % sorted(letters))

# What each mode must show, and by omission what it must hide.
WANT = {
    "solo": {"l_park", "park", "browse", "l_name", "name"},
    "host": {"l_park", "park", "browse", "l_pw", "pw", "l_port", "port",
             "l_name", "name"},
    "join": {"l_addr", "addr", "l_pw", "pw", "l_name", "name"},
}
ALL = set().union(*WANT.values())
RADIO = {"solo": dlg.r_solo, "host": dlg.r_host, "join": dlg.r_join}

for mode, want in WANT.items():
    RADIO[mode].SetValue(True)
    dlg._on_mode(None)
    check(dlg.mode() == mode, f"{mode}: the dialog reports its own mode")
    squashed = [c.GetName() for c in dlg.panel.GetChildren()
                if c.IsShown() and c.GetSize().height < 15]
    check(not squashed, f"{mode}: every box is there to land on {squashed}")
    shown = {n for n in ALL if getattr(dlg, n).IsShown()}
    check(shown == want,
          f"{mode}: shows exactly its own fields"
          + ("" if shown == want else
             f" (extra={sorted(shown - want)} missing={sorted(want - shown)})"))
    check(dlg.explain.GetValue().strip() != "",
          f"{mode}: explains itself in a tab-reachable field")

# The password is the only thing keeping strangers out of a shared park, so a
# blank one must not get through on host/join.
for mode in ("host", "join"):
    RADIO[mode].SetValue(True)
    dlg._on_mode(None)
    dlg.pw.SetValue("   ")
    blocked = {"hit": False}
    real = wx.MessageBox
    wx.MessageBox = lambda *a, **k: blocked.update(hit=True)
    evt = wx.CommandEvent(wx.EVT_BUTTON.typeId, wx.ID_OK)
    evt.Skip(False)
    dlg._on_ok(evt)
    wx.MessageBox = real
    check(blocked["hit"], f"{mode}: refuses a blank password")

dlg.Destroy()

# Hosting must call the server's real constructor. Checked by signature rather
# than by binding a port -- a smoke test shouldn't open one.
import inspect                                          # noqa: E402
import tff_server                                       # noqa: E402
sig = inspect.signature(tff_server.build_server)
for p in ("save_path", "password", "host", "port"):
    check(p in sig.parameters, f"tff_server.build_server still takes {p!r}")
src = inspect.getsource(play.start_host)
check("build_server" in src and "serve_forever" in src,
      "start_host builds the real server and serves it")
check("daemon=True" in src,
      "the host thread is a daemon (closing the console stops the world)")

# Your sign-in is yours, not this copy of the game's. A new copy opened with
# made-up defaults as if they'd always been there (the keeper, 29 Dec 2026).
import json                                             # noqa: E402
import os                                               # noqa: E402
import types                                            # noqa: E402
was = {k: os.environ.pop(k, None) for k in ("APPDATA", "TFF_USER_DATA")}
os.environ["APPDATA"] = str(play.SETTINGS.parent)
kept = play._settings_file()
check(tff_engine.USER_DATA_DIR not in kept.parents
      and play.SETTINGS.parent in kept.parents,
      "your sign-in is kept in your own folder, not in the game's")
os.environ["TFF_USER_DATA"] = "somewhere"
check(play._settings_file().parent == tff_engine.USER_DATA_DIR,
      "a copy told where to keep things keeps it there")
for k, v in was.items():
    os.environ.pop(k, None)
    if v is not None:
        os.environ[k] = v

fresh = play.LauncherDialog()
check((fresh.addr.GetValue(), fresh.pw.GetValue(), fresh.name.GetValue())
      == ("", "", ""), "with nothing saved, nothing's made up")
fresh.Destroy()
play.BEFORE.write_text(json.dumps({
    "mode": "join", "addr": "moss.test/park", "password": "latchkey",
    "name": "Quill"}), encoding="utf-8")
old = play.LauncherDialog()
check((old.addr.GetValue(), old.pw.GetValue(), old.name.GetValue())
      == ("moss.test/park", "latchkey", "Quill"),
      "what an older copy saved is still found")
old.Destroy()

# Opening the game goes back to the park you were in.
opened = []


class Window:
    def __init__(self, park, name="", server=None, password=None, got_in=None,
                 change=None):
        self.__dict__.update(server=server, password=password, name=name,
                             got_in=got_in, change=change, closed=False)
        self.looked = 0
        self.updates = self
        opened.append(self)

    def look(self):
        self.looked += 1

    def Show(self):
        pass

    def Close(self):
        self.closed = True

    def _append(self, *a):
        pass


play.tff_console = types.SimpleNamespace(ConsoleFrame=Window)
check(not play.straight_in(play.load_settings()),
      "one that's never got in is asked")
play.open_park()
opened[-1].got_in()
check(play.straight_in(play.load_settings()) and play.SETTINGS.exists(),
      "once you've got in, the next time goes straight there")
check((opened[-1].server, opened[-1].password, opened[-1].name)
      == ("moss.test/park", "latchkey", "Quill"), "as you, to that park")
check(opened[-1].looked == 1, "and it looks for a newer version")
check(not play.straight_in(dict(play.load_settings(), mode="host")),
      "but hosting is never opened by itself")

# Change park: cancelling keeps the one you're in; choosing closes it.
play.ask = lambda: False
opened[-1].change()
check(len(opened) == 1 and not opened[0].closed, "changing your mind stays put")
play.ask = lambda: True
opened[-1].change()
check(len(opened) == 2 and opened[0].closed, "another park closes the first")
play.start_host = lambda *a, **k: "http://127.0.0.1:1"
play.save_settings(dict(play.load_settings(), mode="host", port="1", park="p.json"))
play.open_park()
check(opened[-1].change is None and opened[-1].server,
      "a park you're hosting has no Change: closing it would shut it")

print()
if _failures:
    print(f"LAUNCHER SMOKE FAILED ({len(_failures)}): " + "; ".join(_failures))
    sys.exit(1)
print("Launcher smoke PASSED -- every mode builds and shows only its own fields.")
