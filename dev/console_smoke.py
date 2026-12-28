"""Console responsiveness smoke test: the window must survive a stalled park.

The console talks to a park that can take a long time to answer, and that is
NOT a bug in the park: tff_server does all its work under one lock, and its
Heartbeat takes that lock every 5s to tick the world -- a tick that can
advance up to 48 game-hours at once whenever last_tick is stale (i.e. every
time the server has been off for a while). Anything asking the park a question
during that tick simply waits. tff_client's 20s timeouts bound the wait; they
don't remove it.

So the console's rule is: the UI thread NEVER calls the backend. It queues,
and a worker answers via wx.CallAfter. Break that rule and the window locks up
-- invisibly on 127.0.0.1 where everything answers instantly, and constantly
over a real network.

This test stalls the backend on purpose and asserts the window still works.
It's the only thing standing between that rule and a silent regression, since
the symptom (a frozen window) looks identical to "the server is slow."

Run from project root:   python dev/console_smoke.py

Never touches the real save (the backend is a fake; no park is opened).
Exit 0 = the console stays alive while the park stalls.
"""

import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Never touch the real player's user_data -- see dev/_sandbox.py.
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import wx
_sandbox.quiet_windows()

import tff_engine
import tff_client
import tff_sound

STALL = 2.0          # seconds the fake park takes to answer anything
PROBE_MS = 100       # how often we check the UI thread is still alive

_failures = []


def check(cond, label):
    print(("  PASS  " if cond else "  FAIL  ") + label)
    if not cond:
        _failures.append(label)


# Audio + NVDA are irrelevant here and slow; silence them.
tff_sound.ensure_sounds = lambda *a, **k: None
tff_sound.nvda_speak = lambda *a, **k: None
tff_sound.play_sound = lambda *a, **k: None


class StalledBackend:
    """A park that takes STALL seconds to answer -- i.e. one whose heartbeat
    is mid-tick. Same interface as tff_client.LocalBackend/ServerBackend."""

    def __init__(self, *a, **k):
        self.commands = []

    def command(self, text, say=None):
        time.sleep(STALL)
        self.commands.append(text)
        return "reply to %r" % text

    def read_new(self, seen):
        time.sleep(STALL)
        return [], seen

    def feed_count(self):
        return 0


tff_client.LocalBackend = StalledBackend
tff_engine.ensure_user_data_dir()
tff_engine.load_types()
tff_engine.load_text_assets()

import tff_console                                     # noqa: E402

app = wx.App(False)

# --- 1. Construction must not wait on the park ------------------------
# The opening `look` used to run in __init__ BEFORE Show(), so a slow park
# meant no window ever appeared and the app looked hung at launch.
t0 = time.time()
frame = tff_console.ConsoleFrame("smoke_park.json", name="smoke")
# Off-screen and WITHOUT taking focus. This test has to really show a window
# (that a window appears at all during a stall is the thing being checked), but
# a plain Show() yanked the desktop focus away mid-run -- which for a screen
# reader user means NVDA starts reading a test console over whatever they were
# actually doing. Hit for real during a run of the suite. A test must never
# take the screen away from the person running it.
# ShowWithoutActivating is MSW/macOS; Show() is the GTK fallback.
frame.SetPosition((-32000, -32000))
if hasattr(frame, "ShowWithoutActivating"):
    frame.ShowWithoutActivating()
else:
    frame.Show()
construct = time.time() - t0
check(construct < 1.0,
      f"window appears while the park stalls ({construct:.2f}s, must be < 1s)")
check("reaching the park" in frame.transcript.GetValue(),
      "shows a placeholder instead of an empty window")

# --- 2. The UI thread must keep running while the park is stalled -----
ticks = []
probe = wx.Timer(frame)
frame.Bind(wx.EVT_TIMER, lambda e: ticks.append(time.time()), probe)
probe.Start(PROBE_MS)

# Type a command mid-stall: the other path that used to block the UI thread.
wx.CallLater(300, lambda: (frame.input.ChangeValue("look at village"),
                           frame.on_enter(None)))

# Wait out both stalls (the command serializes behind the opening look --
# correct: a stalled park stalls everything) plus margin.
run_ms = int(STALL * 2000) + 1500
wx.CallLater(run_ms, app.ExitMainLoop)
app.MainLoop()

expected = run_ms / PROBE_MS
# 0.75, not 0.5. A single blocking call costs only its own STALL seconds of
# ticks, so a slack threshold still passes while the window is visibly locked
# up -- measured: 32/55 ticks with one UI-thread call reintroduced, which a
# 50% bar waves through. The fix holds ~90%+, so 75% separates them cleanly
# while leaving room for a slow machine.
check(len(ticks) > expected * 0.75,
      f"UI thread stayed responsive ({len(ticks)} ticks, "
      f"~{expected:.0f} expected, ~0 if frozen)")

# --- 3. Nothing typed during the stall may be lost --------------------
text = frame.transcript.GetValue()
check("look at village" in text,
      "a command typed during the stall still ran and landed")
check("look at village" in text and "reaching the park" not in text,
      "the placeholder was replaced once the park answered")

# --- 4. The transcript stays bounded, and keeps the NEWEST end ---------
# _append used to hand the whole control back to ChangeValue on every single
# message, which is the moment before the keeper types their next command --
# the worst time to make the screen reader digest a fresh twenty thousand
# characters. It appends now, and trims from the front only when it must. Both
# halves need pinning: unbounded growth is a slow freeze, and trimming from the
# wrong end silently throws away the reply that just arrived.
for i in range(60):
    frame._append("> command %d" % i, "reply %d %s" % (i, "x" * 400))
size = frame.transcript.GetLastPosition()
check(size <= frame.SCROLLBACK + 2000,
      f"the transcript stays bounded however long you play ({size} chars)")
tail = frame.transcript.GetValue()
check("command 59" in tail and "reply 59" in tail,
      "and keeps the newest end, not the oldest")
check("command 59" in tail and "command 0" not in tail,
      "trimming takes from the front")

# Reading back through it: somebody else's move used to throw you to the bottom.
frame.transcript.HasFocus = lambda: True
# (Windows counts a line's end as two, and GetValue hands back one.)
frame.transcript.SetInsertionPoint(
    tail.replace("\n", "\r\n").index("> command 40"))
frame._append("> somebody else", "did something")
at = frame.transcript.GetInsertionPoint()
check(frame.transcript.GetRange(at, at + 12) == "> command 40"  # still on it
      and "somebody else" in frame.transcript.GetValue(),
      "somebody reading back stays on the line they were on")
frame.transcript.HasFocus = lambda: False
frame._append("> mine", "answer")
check(frame.transcript.GetInsertionPoint() == frame.transcript.GetLastPosition(),
      "and otherwise it follows the newest")

frame.Destroy()

print()
if _failures:
    print(f"CONSOLE SMOKE FAILED ({len(_failures)}): " + "; ".join(_failures))
    sys.exit(1)
print("Console smoke PASSED -- the window survives a stalled park.")
