r"""
Time for Family -- the launcher. Double-click this; pick how you want to play.

    Just me          your park, on this machine, nothing else running.
    Host and play    your park, open for kins and friends to join.
    Join someone     play in a park someone else is hosting.

This replaces play.bat / host.bat / join.bat, which asked for the password at
a cmd prompt and made hosting a two-window ritual (leave the black window
open, then run the other one). A console prompt is a miserable thing to meet
with a screen reader, and it was the reason relaunching wasn't worth it.

Hosting runs the server in this process, in a background thread, and points
the console at it -- so "host" and "play" are one window, not two. Closing the
console stops the world, exactly as closing host.bat's window did.

Your choices (including the password) are remembered in your own launcher.json
so the next launch is double-click, Enter. That file is local and gitignored;
the password is a door-lock for your park, kept in plain text there.
"""

import importlib.machinery
import json
import os
import secrets
import socket
import sys
import threading
from pathlib import Path

import wx

# Only Windows' Python counts .pyw as Python, so anywhere else tff_console
# couldn't be found and the launcher stopped here.
if ".pyw" not in importlib.machinery.SOURCE_SUFFIXES:
    importlib.machinery.SOURCE_SUFFIXES.append(".pyw")
    sys.path_importer_cache.clear()

import tff_engine
import tff_console
import tff_sound


def _settings_file():
    """Where your sign-in is kept: with YOU, not with this copy of the game.

    It was in the game's own folder, so a new copy started knowing nothing, and
    showed its made-up defaults as if they were what you'd said (the keeper, 29
    Dec 2026: "even updates to clients don't do that"). On a Mac and on Linux the
    installed game already keeps everything in your own folder, and says so in
    TFF_USER_DATA."""
    yours = os.environ.get("APPDATA")
    if yours and not os.environ.get("TFF_USER_DATA"):
        return Path(yours) / "Time for Family" / "launcher.json"
    return tff_engine.USER_DATA_DIR / "launcher.json"


SETTINGS = _settings_file()
# Where it was before, so nobody has to sign in again for it having moved.
BEFORE = tff_engine.USER_DATA_DIR / "launcher.json"
DEFAULT_PARK = tff_engine.USER_DATA_DIR / "server_park.json"

MODE_SOLO, MODE_HOST, MODE_JOIN = "solo", "host", "join"


def load_settings():
    for kept in (SETTINGS, BEFORE):
        try:
            return dict(json.loads(kept.read_text(encoding="utf-8")))
        except Exception:
            continue
    return {}


def save_settings(d):
    try:
        SETTINGS.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS.write_text(json.dumps(d, indent=2), encoding="utf-8")
    except Exception:
        pass                      # never block play over a settings write


def port_is_free(port, host="127.0.0.1"):
    """True if nothing is listening. Checked BEFORE hosting so a port clash
    says so plainly instead of throwing a WinError at a blind user."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.4)
        return s.connect_ex((host, int(port))) != 0


class LauncherDialog(wx.Dialog):
    """Pick a mode; only that mode's fields are on screen.

    Hidden, not greyed out: a disabled control still sits in the tab order and
    reads out, so greying it leaves a screen-reader user tabbing through fields
    that don't apply. Hiding removes it from the walk entirely.
    """

    def __init__(self):
        super().__init__(None, title="Time for Family", size=(520, 400))
        s = load_settings()
        panel = self.panel = wx.Panel(self)
        outer = wx.BoxSizer(wx.VERTICAL)

        # Radios, not a RadioBox: NVDA announces only the selected item of a
        # RadioBox, so the other modes are effectively invisible until you
        # arrow onto them.
        outer.Add(wx.StaticText(panel, label="How do you want to play?"),
                  0, wx.LEFT | wx.TOP, 8)
        self.r_solo = wx.RadioButton(panel, label="&Just me",
                                     style=wx.RB_GROUP)
        self.r_host = wx.RadioButton(panel, label="&Host and play "
                                                  "(kins and friends can join)")
        self.r_join = wx.RadioButton(panel, label="J&oin someone else's park")
        for r in (self.r_solo, self.r_host, self.r_join):
            outer.Add(r, 0, wx.LEFT | wx.TOP, 8)
            r.Bind(wx.EVT_RADIOBUTTON, self._on_mode)

        # Every label is created BEFORE its field so NVDA pairs them.
        self.fields = wx.BoxSizer(wx.VERTICAL)

        self.l_park = wx.StaticText(panel, label="Par&k file:")
        self.park = wx.TextCtrl(panel, value=s.get("park") or str(DEFAULT_PARK))
        self.park.SetName("Park file")
        self.browse = wx.Button(panel, label="B&rowse...")
        self.browse.Bind(wx.EVT_BUTTON, self._on_browse)

        self.l_addr = wx.StaticText(panel, label="&Address of the park:")
        self.addr = wx.TextCtrl(panel, value=s.get("addr") or "")
        self.addr.SetName("Address of the park")

        self.l_pw = wx.StaticText(panel, label="Pass&word:")
        self.pw = wx.TextCtrl(panel, value=s.get("password") or "")
        self.pw.SetName("Password")

        self.l_port = wx.StaticText(panel, label="Por&t:")
        self.port = wx.TextCtrl(panel, value=str(s.get("port") or 8765))
        self.port.SetName("Port")

        self.l_name = wx.StaticText(panel, label="Your &name:")
        self.name = wx.TextCtrl(panel, value=s.get("name") or "")
        self.name.SetName("Your name")

        for w in (self.l_park, self.park, self.browse,
                  self.l_addr, self.addr,
                  self.l_pw, self.pw,
                  self.l_port, self.port,
                  self.l_name, self.name):
            self.fields.Add(w, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 8)
        outer.Add(self.fields, 1, wx.EXPAND)

        # A read-only TextCtrl, not StaticText: static text isn't reachable by
        # Tab, so an explanation parked in one is invisible to a screen reader.
        self.explain = wx.TextCtrl(
            panel, style=wx.TE_READONLY | wx.TE_MULTILINE | wx.TE_WORDWRAP)
        self.explain.SetName("What this mode does")
        self.explain.SetMinSize((-1, 62))
        for box in (self.park, self.addr, self.pw, self.port, self.name,
                    self.explain):
            tff_sound.name_box(box)
        outer.Add(self.explain, 0, wx.EXPAND | wx.ALL, 8)

        row = wx.BoxSizer(wx.HORIZONTAL)
        ok = wx.Button(panel, wx.ID_OK, label="&Play")
        ok.SetDefault()
        row.Add(ok, 0, wx.RIGHT, 6)
        row.Add(wx.Button(panel, wx.ID_CANCEL, label="&Cancel"))
        outer.Add(row, 0, wx.ALL, 8)

        panel.SetSizer(outer)
        self.Bind(wx.EVT_BUTTON, self._on_ok, ok)

        {MODE_SOLO: self.r_solo, MODE_HOST: self.r_host,
         MODE_JOIN: self.r_join}.get(s.get("mode"), self.r_solo).SetValue(True)
        self._on_mode(None)
        # The first box that's really there: joining somebody else's park hides
        # the park file, and focus on a hidden box is silence.
        (self.addr if self.mode() == MODE_JOIN else self.park).SetFocus()

    def mode(self):
        if self.r_host.GetValue():
            return MODE_HOST
        if self.r_join.GetValue():
            return MODE_JOIN
        return MODE_SOLO

    def _on_mode(self, _evt):
        m = self.mode()
        show = {
            MODE_SOLO: (self.l_park, self.park, self.browse,
                        self.l_name, self.name),
            MODE_HOST: (self.l_park, self.park, self.browse, self.l_pw,
                        self.pw, self.l_port, self.port, self.l_name,
                        self.name),
            MODE_JOIN: (self.l_addr, self.addr, self.l_pw, self.pw,
                        self.l_name, self.name),
        }[m]
        for w in (self.l_park, self.park, self.browse, self.l_addr, self.addr,
                  self.l_pw, self.pw, self.l_port, self.port,
                  self.l_name, self.name):
            w.Show(w in show)
        self.explain.SetValue({
            MODE_SOLO: "Your park, on this machine. Nothing is shared and "
                       "nothing else needs to be running.",
            MODE_HOST: "Your park, open to others. The server runs inside "
                       "this window -- no second window to keep open. You're "
                       "the owner: type 'help people' to say who can come in, "
                       "and what they can do. Closing the console stops the "
                       "world.",
            MODE_JOIN: "Play in a park someone else is hosting. You need the "
                       "address, and the password they gave you.",
        }[m])
        # As tall as this mode's boxes need. The window used to be one size for
        # all of them, and hosting has the most: the port and your name were
        # squashed to no height at all, and Tab went straight past them. The
        # keeper, 29 Dec 2026: "I get 0 choice as to what port is opened".
        self.SetClientSize((504, self.panel.GetSizer().CalcMin().height))
        self.panel.Layout()

    def _on_browse(self, _evt):
        with wx.FileDialog(self, "Choose a park file",
                           defaultDir=str(tff_engine.USER_DATA_DIR),
                           wildcard="Park saves (*.json)|*.json",
                           style=wx.FD_OPEN) as dlg:
            if dlg.ShowModal() == wx.ID_OK:
                self.park.SetValue(dlg.GetPath())

    def _on_ok(self, evt):
        m = self.mode()
        if m == MODE_JOIN and not self.addr.GetValue().strip():
            wx.MessageBox("Which park? Whoever's hosting it can tell you its "
                          "address.", "Address needed",
                          wx.OK | wx.ICON_WARNING)
            self.addr.SetFocus()
            return
        if m in (MODE_HOST, MODE_JOIN) and not self.pw.GetValue().strip():
            wx.MessageBox("A shared park needs a password -- it's the only "
                          "thing keeping strangers out.", "Password needed",
                          wx.OK | wx.ICON_WARNING)
            self.pw.SetFocus()
            return
        if m == MODE_HOST:
            try:
                p = int(self.port.GetValue().strip())
            except ValueError:
                wx.MessageBox("The port should be a number, like 8765.",
                              "Port", wx.OK | wx.ICON_WARNING)
                self.port.SetFocus()
                return
            if not port_is_free(p):
                wx.MessageBox(
                    "Something is already using port %d -- most likely a park "
                    "you're already hosting. Close it first, or pick another "
                    "port." % p, "Port in use", wx.OK | wx.ICON_WARNING)
                self.port.SetFocus()
                return
        save_settings({
            "mode": m,
            "park": self.park.GetValue().strip(),
            "addr": self.addr.GetValue().strip(),
            "password": self.pw.GetValue(),
            "port": self.port.GetValue().strip(),
            "name": self.name.GetValue().strip() or "you",
        })
        evt.Skip()


def start_host(save_path, password, port, name="", key=""):
    """Run the server in this process so hosting is one window, not two.

    Daemon thread: closing the console ends the process and the world with it
    -- the same contract host.bat had (close the window, stop the world), minus
    the window. Returns the base URL to point the console at.

    `key` is what this window comes in with, and makes `name` the park's owner:
    see tff_people.
    """
    import tff_people
    import tff_server
    if key:
        tff_people.owned_by(save_path, name)
    httpd, _park, hb = tff_server.build_server(
        str(save_path), password, host="0.0.0.0", port=int(port),
        owner_key=key)
    if hb:
        hb.start()
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return "http://127.0.0.1:%d" % int(port)


def where_to_join(port):
    """What to tell somebody else in the house to type. Asking which way out this
    computer would use sends nothing anywhere."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))
            here = s.getsockname()[0]
        except OSError:
            return "Your park is open, on this computer only for now."
    return ("Your park is open. On this computer, people join at 127.0.0.1:%s. "
            "Anywhere else in your house, it's %s:%s." % (port, here, port))


def main():
    tff_engine.ensure_user_data_dir()
    tff_engine.load_types()
    tff_engine.load_text_assets()

    app = wx.App(False)
    s = load_settings()
    if not (straight_in(s) or ask()):
        return 0
    if not open_park():
        return 1
    app.MainLoop()
    return 0


def straight_in(s):
    """Have you been in this park before? Then opening the game is going back
    to it, and nobody's asked anything. Hosting always asks: it opens your park
    to other people, and that should never happen by itself."""
    return bool(s.get("got_in")) and s.get("mode") in (MODE_SOLO, MODE_JOIN)


def ask():
    """The start window. True when they pressed Play; what they chose is kept."""
    dlg = LauncherDialog()
    try:
        return dlg.ShowModal() == wx.ID_OK
    finally:
        dlg.Destroy()


def open_park():
    """Open the park that was last chosen. None if it couldn't be."""
    s = load_settings()
    mode, name, pw = s.get("mode"), s.get("name") or "you", s.get("password")
    addr = s.get("addr") if mode != MODE_SOLO else None
    if mode == MODE_HOST:
        try:
            pw = secrets.token_urlsafe(24)
            addr = start_host(s["park"], s["password"], s["port"], name, pw)
        except Exception as exc:
            wx.MessageBox("Couldn't start the park: %s" % exc,
                          "Not hosting", wx.OK | wx.ICON_ERROR)
            return None

    def got_in():
        save_settings(dict(load_settings(), got_in=True))

    def change():
        # Yours stays open behind the start window until there's another.
        if ask() and open_park():
            frame.Close()

    # A park you're hosting closes with its window, so that one has no Change.
    frame = tff_console.ConsoleFrame(
        s.get("park"), name=name, server=addr, password=pw, got_in=got_in,
        change=None if mode == MODE_HOST else change)
    if mode == MODE_HOST:
        frame._append("", where_to_join(s["port"]))
    frame.updates.look()
    frame.Show()
    return frame


if __name__ == "__main__":
    sys.exit(main())
