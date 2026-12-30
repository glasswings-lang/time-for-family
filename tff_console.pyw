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
import queue
import sys
import threading
from pathlib import Path

import wx

import tff_engine
import tff_play
import tff_vocab
import tff_sound
import tff_update
import tff_feed
import tff_client

# How often (ms) to check whether another player has written the shared park.
# 1s matches the desktop game's heartbeat, so co-op latency is about a second.
POLL_MS = 1000

# EVERY backend call runs on the worker thread, never here.
#
# The backend can block for a long time and it is not this console's fault:
# tff_server does all its work under one park lock, and its Heartbeat takes
# that lock every 5s to tick the world -- a tick that may advance up to 48
# game-hours at once when last_tick is stale (i.e. every time the server has
# been off). A feed poll that lands during that tick waits for it, and
# tff_client's timeouts (20s) only bound the wait, they don't remove it.
#
# Called from the UI thread, that is a frozen window: wx.Timer fires ON the UI
# thread, so a 1s poll doing a 20s request wedges the app and stacks more ticks
# behind it. The opening `look` was worse -- it ran in __init__ before Show(),
# so a slow park meant no window ever appeared.
#
# Rule for this file: the UI thread only ever touches the queue. Results come
# back via wx.CallAfter. A slow or dead park then costs a late transcript line,
# never a locked-up window -- which is what makes a park on a real host (rather
# than 127.0.0.1, where this is invisible) usable at all.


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
    def __init__(self, save_path, name="you", server=None, password=None,
                 got_in=None, change=None):
        """`got_in` is called once the park has answered, and `change` when
        they press Change park (no button without it)."""
        super().__init__(None, title="Time for Family - Console", size=(760, 560))
        self.name = name
        # Two ways to play, same UI: a LOCAL park file, or a REMOTE server.
        # The backend hides which; everything below just calls self.backend.
        if server:
            self.save_path = None
            self.backend = tff_client.ServerBackend(server, password, name)
            self.SetTitle("Time for Family - Console  (%s)" % server)
        else:
            self.save_path = str(save_path)
            tff_engine.STATE_FILE = Path(self.save_path)
            self.backend = tff_client.LocalBackend(self.save_path, name)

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
        for box in (self.transcript, self.input):
            tff_sound.name_box(box)
        self.input.Bind(wx.EVT_TEXT_ENTER, self.on_enter)
        self.input.Bind(wx.EVT_KEY_DOWN, self.on_key)
        sizer.Add(self.input, 0, wx.EXPAND | wx.ALL, 6)
        self._got_in = got_in
        if change:
            other = wx.Button(panel, label="Change &park...")
            other.Bind(wx.EVT_BUTTON, lambda _evt: change())
            sizer.Add(other, 0, wx.LEFT | wx.BOTTOM, 6)

        newer = wx.Button(panel, label="&Update the game...")
        newer.Bind(wx.EVT_BUTTON, lambda _evt: self.updates.take("update"))
        sizer.Add(newer, 0, wx.LEFT | wx.BOTTOM, 6)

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

        self.updates = tff_update.Updater(
            lambda said: self._call_after(self._tell, said), self._yes_to,
            lambda: self._call_after(self.Close))

        # --- the worker: the only thread that ever touches self.backend ---
        self._feed_seen = 0
        self._closing = False
        self._poll_inflight = False
        self._cmd_pending = 0          # commands queued or running
        self._jobs = queue.Queue()
        self._worker = threading.Thread(target=self._work_loop, daemon=True)
        self._worker.start()

        # Opening look. Queued, not called: this used to run here, before
        # Show(), so a park that was slow to answer meant the window never
        # appeared and the whole app looked hung at launch. Now the window
        # comes up immediately saying so, and the park fills it in when it
        # answers.
        self._append("> look", "(reaching the park...)")
        self._jobs.put(("open", None))

        self.timer = wx.Timer(self)
        self.Bind(wx.EVT_TIMER, self.on_poll, self.timer)
        self.timer.Start(POLL_MS)
        self.Bind(wx.EVT_CLOSE, self.on_close)

        self.input.SetFocus()

    # ----- worker thread -------------------------------------------------

    def _work_loop(self):
        """Run backend calls off the UI thread, one at a time, forever.

        Serialized rather than a thread per call: LocalBackend runs the engine
        against the save file, so two overlapping calls could race the same
        park. Serializing costs nothing that matters -- a poll only takes real
        time when the park is stalled, and a command issued then would have
        waited on the same lock anyway.
        """
        while True:
            job = self._jobs.get()
            if job is None:                    # shutdown pill
                return
            kind, payload = job
            try:
                if kind == "open":
                    reply = self.backend.command("look")
                    # Start the feed at 'now' -- only moves made after this
                    # window opens get shown; we don't replay the history.
                    seen = self.backend.feed_count()
                    self._call_after(self._on_open_done, reply, seen, None)
                elif kind == "command":
                    reply = self.backend.command(payload)
                    self._call_after(self._on_command_done, payload, reply)
                elif kind == "poll":
                    entries, seen = self.backend.read_new(payload)
                    self._call_after(self._on_poll_done, entries, seen)
            except Exception as exc:
                if kind == "open":
                    self._call_after(self._on_open_done, None, 0, exc)
                elif kind == "command":
                    self._call_after(
                        self._on_command_done, payload,
                        "Couldn't reach the park to do that: %s" % exc)
                else:
                    # A transient hiccup -- just let the next tick try again.
                    self._call_after(self._on_poll_done, [], None)

    def _call_after(self, fn, *a):
        """wx.CallAfter, but never after the frame is gone -- a late result
        landing on a destroyed window is a crash, and results are ALWAYS late
        here by design."""
        if self._closing:
            return
        wx.CallAfter(fn, *a)

    # ----- results (UI thread) -------------------------------------------

    def _tell(self, said):
        """Something from the game itself, in answer to what they typed."""
        self._append("> update", said)
        tff_sound.nvda_speak(said)

    def _yes_to(self, question):
        """Asked by the updater, from its own thread, which waits here."""
        answered, said = threading.Event(), []

        def ask():
            # With a Cancel, or Escape does nothing in this box.
            said.append(wx.MessageBox(question, "Time for Family",
                                      wx.YES_NO | wx.CANCEL, self) == wx.YES)
            answered.set()
        self._call_after(ask)
        while not answered.wait(1):
            if self._closing:
                return False
        return said[0]

    def _on_open_done(self, reply, seen, exc):
        if self._closing:
            return
        if exc is not None:
            reply = ("Couldn't reach the park: %s\nCheck the address and "
                     "password with the Change park button, or that the "
                     "server is running." % exc)
            seen = 0
        elif self._got_in:
            self._got_in()
        self._feed_seen = seen
        # Replace the placeholder rather than appending under it, so the
        # transcript reads the way it always has: one echo, one reply.
        self.transcript.ChangeValue("")
        reply += self.updates.news()
        self._append("> look", reply)
        tff_sound.nvda_speak(reply)

    def _on_command_done(self, text, reply):
        if self._closing:
            return
        self._cmd_pending = max(0, self._cmd_pending - 1)
        self._append("> " + text, reply + self.updates.news())
        self.SetStatusText(reply.split("\n", 1)[0][:120])
        # Play the sound for what this move actually did (welcome / care / pet /
        # breed_success / breed_fail / arrival / ...), the way the desktop GUI
        # does. Best-effort -- a sound problem never breaks the turn.
        try:
            # The park's own dial decides. Read per turn rather than cached, so
            # 'sounds off' is quiet from the very next reply -- including in a
            # park someone else is hosting, where the change arrives with the
            # state rather than from this window.
            tff_sound.set_muted(not tff_engine.SETTINGS.get("sounds_on", 1))
            cue = tff_play.sound_cue_for(text, reply)
            if cue:
                tff_sound.play_sound(cue)
        except Exception:
            pass
        tff_sound.nvda_speak(reply)

    def _on_poll_done(self, entries, seen):
        if self._closing:
            return
        self._poll_inflight = False
        if seen is not None:
            self._feed_seen = seen
        # ONE sound and ONE spoken line per poll, however many things happened.
        #
        # This used to fire per entry, in a loop. nvdaController_speakText does
        # not queue -- it cuts off whatever is being said -- so four kins moving
        # at once meant four chimes on top of each other and only the tail of
        # the last sentence, over and over. The keeper had to shut the whole server
        # down to make it stop, which is not a volume problem, it is a design
        # one: the park should never be able to talk over itself.
        spoken, cue = [], None
        for e in entries:
            who = e.get("who", "someone")
            if who == self.name:
                continue                       # our own move -- already shown
            text = e.get("text", "")
            news = tff_feed.as_news(who, text)
            self._append("[%s]" % who, news)
            spoken.append(news if news.startswith(who)
                          else "%s. %s" % (who, news))
            if cue is None:
                try:
                    cue = tff_play.sound_cue_for("", text) or "care"
                except Exception:
                    cue = None
        # Muted means not spoken and not chimed -- NOT not shown. The lines
        # above already went into the transcript; nothing is lost, it just
        # stops shouting.
        if spoken and tff_engine.SETTINGS.get("others_announced", 1):
            try:
                # The park's own dial, same as the command path. Without this
                # the switch quieted your own moves and left everyone else's
                # chiming -- which is most of the noise in a shared park.
                tff_sound.set_muted(not tff_engine.SETTINGS.get("sounds_on", 1))
                if cue:
                    tff_sound.play_sound(cue)
            except Exception:
                pass
            tff_sound.nvda_speak(" ".join(spoken))

    def on_close(self, evt):
        self._closing = True
        try:
            self.timer.Stop()
        except Exception:
            pass
        self._jobs.put(None)
        evt.Skip()

    SCROLLBACK = 20000

    def _append(self, echo, reply):
        """Add one command echo and its reply to the transcript, trimming the
        scrollback so it can't grow without bound.

        APPENDS. It used to read the whole transcript back, glue the new block
        on, and hand all twenty thousand characters to ChangeValue -- so every
        single message rewrote the entire control from scratch. wx tells the
        screen reader the value changed, and NVDA then has a whole new
        twenty-thousand-character control in front of it rather than one short
        block added at the end. That lands right where the keeper is about to
        type the next command, which is the worst possible moment for the
        window to be busy.

        Trimming still happens, just from the front and only when it's actually
        needed, so the common message costs one append and nothing else.
        """
        # Somebody reading back through it stays where they are. It used to
        # throw them to the bottom each time anybody else did something.
        reading = self.transcript.HasFocus()
        at = self.transcript.GetInsertionPoint()
        self.transcript.AppendText("%s\n%s\n\n" % (echo, reply))
        over = self.transcript.GetLastPosition() - self.SCROLLBACK
        if over > 0:
            self.transcript.Remove(0, over)
        if reading:
            self.transcript.SetInsertionPoint(max(0, at - max(0, over)))
            return
        self.transcript.SetInsertionPointEnd()
        self.transcript.ShowPosition(self.transcript.GetLastPosition())

    def on_enter(self, _evt):
        text = self.input.GetValue().strip()
        self.input.ChangeValue("")
        if not text:
            return
        # The same leaving words the terminal takes (park_words/leaving.txt).
        # These were two separate hardcoded lists that disagreed -- 'bye' only
        # worked here and 'q' only worked there, so which word closed the game
        # depended on how you'd opened it.
        if text.lower() in tff_vocab.leaving_words(tff_play._vocab_dir()):
            self.Close()
            return
        self._history.append(text)
        self._hist_pos = None
        if self.updates.take(text):         # about this window, not the park
            return
        # The backend runs the command (local or remote) AND records the move
        # to the shared feed for us, so other players see it. Our own move is
        # shown by _on_command_done and filtered out of the feed poll by name,
        # so it never double-shows.
        #
        # Queued, not called: this ran on the UI thread, so every command froze
        # the window for as long as the park took to answer -- up to the
        # client's 20s timeout. Typing ahead now works instead of being eaten:
        # the worker runs them in the order you sent them.
        self._cmd_pending += 1
        self.SetStatusText("Working...")
        self._jobs.put(("command", text))

    def on_key(self, evt):
        """Up / Down walk back and forth through command history."""
        tff_sound.hush()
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
        """Once a second, ask the worker to pull any moves other players have
        posted to the shared feed -- their words, spoken aloud, so co-op reads
        like a room you're both standing in. The read itself happens on the
        worker; _on_poll_done paints the result.

        Two guards, both load-bearing. Skip while a poll is already out, or a
        slow park stacks a new request every second behind the stuck one and
        the backlog never drains. Skip while a command is pending so your own
        move doesn't queue behind a poll you don't care about.
        """
        if self._closing or self._poll_inflight or self._cmd_pending:
            return
        self._poll_inflight = True
        self._jobs.put(("poll", self._feed_seen))


def main():
    # Local:  python tff_console.pyw <park.json> [name]
    # Server: python tff_console.pyw --server http://host:port --password S [--name N]
    args = sys.argv[1:]
    server = password = None
    name = None
    positional = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--server" and i + 1 < len(args):
            server = args[i + 1]; i += 2
        elif a == "--password" and i + 1 < len(args):
            password = args[i + 1]; i += 2
        elif a == "--name" and i + 1 < len(args):
            name = args[i + 1]; i += 2
        else:
            positional.append(a); i += 1

    tff_engine.ensure_user_data_dir()
    tff_engine.load_types()
    tff_engine.load_text_assets()

    app = wx.App(False)
    if server:
        frame = ConsoleFrame(None, name=name or "you", server=server, password=password)
    else:
        save_path = Path(positional[0]).expanduser() if positional else tff_engine.STATE_FILE
        pname = name or (positional[1] if len(positional) > 1 else "you")
        frame = ConsoleFrame(save_path, name=pname)
    frame.Show()
    app.MainLoop()


if __name__ == "__main__":
    main()
