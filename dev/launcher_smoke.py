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
play.SETTINGS = pathlib.Path(tempfile.mkdtemp()) / "launcher.json"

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

print()
if _failures:
    print(f"LAUNCHER SMOKE FAILED ({len(_failures)}): " + "; ".join(_failures))
    sys.exit(1)
print("Launcher smoke PASSED -- every mode builds and shows only its own fields.")
