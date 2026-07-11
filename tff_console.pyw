r"""
Time for Family -- a MUD-style console.

One input line, one scrolling transcript. You type a command, it runs through
the SAME text layer the kins play (tff_play.command) and speaks the reply
through NVDA. When another player sharing the same park file makes a move, it
drops into your transcript in real time. No widgets, no clicking, nothing to
hunt for with Tab -- the game is text; this just gives it a window, a screen
reader, and live co-op.

    python tff_console.pyw                                 # your main park
    python tff_console.pyw user_data\scratch_park.json     # a named / shared park

Point two of these (or a console and a kin) at the same save file and you're
two keepers tending one park.
"""

import json
import os
import sys
from pathlib import Path

import wx

import tff_engine
import tff_play
import tff_sound
import tff_feed

# How often (ms) to check whether another player has written the shared park.
# 1s matches the desktop game's heartbeat, so co-op latency is about a second.
POLL_MS = 1000


def _file_sig(path):
    """Cheap fingerprint (mtime_ns, size) of the save file, or None if it
    isn't there. A single stat -- light enough to poll once a second."""
    try:
        st = os.stat(path)
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def _snapshot(path):
    """A light picture of the park read straight from the save file (a plain
    JSON read -- no engine side effects, no time advance): creature id -> name
    across rooms, village, and den, plus room id -> name. Diffing two of these
    tells us what another player just did."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return {"creatures": {}, "rooms": {}}
    creatures, rooms = {}, {}
    for r in data.get("rooms", []):
        rooms[r.get("id")] = r.get("name", "a room")
        for c in r.get("creatures", []):
            creatures[c.get("id")] = c.get("name", "a creature")
    for c in data.get("village", []):
        creatures[c.get("id")] = c.get("name", "a creature")
    for c in data.get("den", []):
        creatures[c.get("id")] = c.get("name", "a creature")
    return {"creatures": creatures, "rooms": rooms}


def _diff_message(before, after):
    """Compose a one-line 'another keeper did X' from two snapshots, or a
    plain fallback when the change is something we can't name at this
    granularity (a care top-up, a rename)."""
    new_rooms = [n for i, n in after["rooms"].items() if i not in before["rooms"]]
    arrived = [n for i, n in after["creatures"].items()
               if i not in before["creatures"]]
    departed = [n for i, n in before["creatures"].items()
                if i not in after["creatures"]]
    parts = []
    if new_rooms:
        parts.append("a new home is ready - " + ", ".join(new_rooms))
    if arrived:
        parts.append("arrived: " + ", ".join(arrived))
    if departed:
        parts.append("moved on: " + ", ".join(departed))
    if parts:
        return "Another keeper tended the park: " + "; ".join(parts) + "."
    return "Another keeper tended the park."


class ConsoleFrame(wx.Frame):
    def __init__(self, save_path, name="you"):
        super().__init__(None, title="Time for Family - Console", size=(760, 560))
        self.save_path = str(save_path)
        self.name = name
        # Point the engine (and the text layer that reads it) at our park.
        tff_engine.STATE_FILE = Path(self.save_path)

        panel = wx.Panel(self)
        sizer = wx.BoxSizer(wx.VERTICAL)

        # Labels are created BEFORE the controls they describe so NVDA reads
        # each label with its own field, not the field above it.
        sizer.Add(wx.StaticText(panel, label="Transcript:"), 0, wx.LEFT | wx.TOP, 6)
        self.transcript = wx.TextCtrl(
            panel, style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_DONTWRAP,
        )
        self.transcript.SetName("Transcript")
        sizer.Add(self.transcript, 1, wx.EXPAND | wx.ALL, 6)

        sizer.Add(wx.StaticText(panel, label="Command:"), 0, wx.LEFT, 6)
        self.input = wx.TextCtrl(panel, style=wx.TE_PROCESS_ENTER)
        self.input.SetName("Command")
        self.input.SetToolTip(
            "Type a command and press Enter (look, adopt cat, dig 30, "
            "move Misy to Indoor 1, care for Indoor 1, pet Wisker). "
            "Up/Down recalls earlier commands. 'quit' closes the window."
        )
        self.input.Bind(wx.EVT_TEXT_ENTER, self.on_enter)
        self.input.Bind(wx.EVT_KEY_DOWN, self.on_key)
        sizer.Add(self.input, 0, wx.EXPAND | wx.ALL, 6)

        panel.SetSizer(sizer)
        self.CreateStatusBar()

        # Command history for Up/Down recall (a MUD staple, and it spares a
        # screen-reader user from retyping).
        self._history = []
        self._hist_pos = None

        try:
            tff_sound.ensure_sounds()
        except Exception:
            pass

        # Opening look: show and speak the current park, then note our
        # baseline (own_sig = the file as it stands after that look's save;
        # snap = who's in the park now) so the watch has something to compare.
        opening = tff_play.command(self.save_path, "look")
        self._append("> look", opening)
        # Start the feed reader at 'now' -- only moves made AFTER this window
        # opens get shown; we don't replay the whole history on launch.
        self._feed_seen = tff_feed.count(self.save_path)
        wx.CallAfter(tff_sound.nvda_speak, opening)

        self.timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self.on_poll, self.timer)
        self.timer.Start(POLL_MS)

        self.input.SetFocus()

    def _append(self, echo, reply):
        """Add one command echo and its reply to the transcript, trimming the
        scrollback so it can't grow without bound."""
        block = "%s\n%s\n\n" % (echo, reply)
        existing = self.transcript.GetValue()
        combined = existing + block
        if len(combined) > 20000:
            combined = combined[-20000:]
        self.transcript.ChangeValue(combined)
        self.transcript.SetInsertionPointEnd()
        self.transcript.ShowPosition(self.transcript.GetLastPosition())

    def on_enter(self, _evt):
        text = self.input.GetValue().strip()
        self.input.ChangeValue("")
        if not text:
            return
        if text.lower() in ("quit", "exit", "bye"):
            self.Close()
            return
        self._history.append(text)
        self._hist_pos = None
        try:
            reply = tff_play.command(self.save_path, text)
        except Exception as exc:
            reply = "Something went wrong running that: %s" % exc
        self._append("> " + text, reply)
        # Post our move to the shared feed so any other player's console sees
        # what we did, in words. We advance our own feed cursor past it so the
        # poll doesn't echo it back to us.
        tff_feed.append(self.save_path, self.name, "%s -> %s" % (text, reply))
        self._feed_seen = tff_feed.count(self.save_path)
        self.SetStatusText(reply.split("\n", 1)[0][:120])
        tff_sound.nvda_speak(reply)

    def on_key(self, evt):
        """Up / Down walk back and forth through command history."""
        code = evt.GetKeyCode()
        if code == wx.WXK_UP and self._history:
            if self._hist_pos is None:
                self._hist_pos = len(self._history)
            self._hist_pos = max(0, self._hist_pos - 1)
            self.input.ChangeValue(self._history[self._hist_pos])
            self.input.SetInsertionPointEnd()
        elif code == wx.WXK_DOWN and self._history:
            if self._hist_pos is None:
                evt.Skip()
                return
            self._hist_pos += 1
            if self._hist_pos >= len(self._history):
                self._hist_pos = None
                self.input.ChangeValue("")
            else:
                self.input.ChangeValue(self._history[self._hist_pos])
                self.input.SetInsertionPointEnd()
        else:
            evt.Skip()

    def on_poll(self, _evt):
        """Once a second, pull any moves other players have posted to the shared
        feed into the transcript -- their words, and spoken aloud -- so co-op
        reads like a room you're both standing in, not a vague 'someone tended
        the park'. A no-op when the feed hasn't grown."""
        entries, self._feed_seen = tff_feed.read_new(self.save_path, self._feed_seen)
        for e in entries:
            who = e.get("who", "someone")
            if who == self.name:
                continue                       # our own move -- already shown
            text = e.get("text", "")
            self._append("[%s]" % who, text)
            try:
                tff_sound.play_sound("care")
            except Exception:
                pass
            tff_sound.nvda_speak("%s. %s" % (who, text))


def main():
    tff_engine.ensure_user_data_dir()
    tff_engine.load_types()
    tff_engine.load_text_assets()
    save_path = Path(sys.argv[1]).expanduser() if len(sys.argv) > 1 else tff_engine.STATE_FILE
    name = sys.argv[2] if len(sys.argv) > 2 else "you"
    app = wx.App(False)
    frame = ConsoleFrame(save_path, name)
    frame.Show()
    app.MainLoop()


if __name__ == "__main__":
    main()
