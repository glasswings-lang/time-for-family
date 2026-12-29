"""
Time for Family -- sound generation + NVDA speech (the presentation's voice).

Synthesises the chime .wav files on first run, plays them, and pushes
announcements to the screen reader: NVDA via its controller DLL, or VoiceOver
on a Mac. Imported by
the UI modules. The mute flag lives here with its only reader (play_sound);
the UI toggles it through set_muted()/is_muted().
"""

import ctypes
import functools
import math
import struct
import sys
import wave
from pathlib import Path

import wx
import wx.adv

from tff_engine import PROJECT_DIR, SOUNDS_DIR


# ===== Sound generation (stdlib only) =====

# Each entry: list of (frequency_hz, time_offset_seconds) — additive sine notes.
SOUND_RECIPES = {
    "welcome":       [(523, 0.00), (659, 0.10), (784, 0.20)],
    "care":          [(880, 0.00)],
    "pet":           [(659, 0.00)],
    "breed_success": [(523, 0.00), (659, 0.10), (784, 0.20), (1047, 0.30)],
    "breed_fail":    [(440, 0.00), (392, 0.10)],
    "arrival":          [(784, 0.00), (988, 0.15)],
    "expecting_summary": [(659, 0.00), (784, 0.10), (988, 0.20)],
    "pair_formed":   [(523, 0.00), (659, 0.08), (784, 0.16), (1047, 0.24)],
    "meter_low":     [(196, 0.00)],
}


def synthesize(notes, total_duration=0.5, sample_rate=22050, volume=0.25):
    n = int(total_duration * sample_rate)
    out = []
    for i in range(n):
        t = i / sample_rate
        s = 0.0
        for freq, offset in notes:
            note_t = t - offset
            if note_t < 0:
                continue
            note_dur = total_duration - offset
            if note_t >= note_dur:
                continue
            # per-note envelope: quick attack, slower decay, prevents clicks
            env = min(1.0, note_t * 30.0, (note_dur - note_t) * 8.0)
            s += volume * env * math.sin(2.0 * math.pi * freq * note_t)
        s = max(-1.0, min(1.0, s))
        out.append(int(s * 32767))
    return out, sample_rate


def write_wav(path, samples, sample_rate):
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack(f"<{len(samples)}h", *samples))


def ensure_sounds():
    SOUNDS_DIR.mkdir(parents=True, exist_ok=True)
    for name, notes in SOUND_RECIPES.items():
        path = SOUNDS_DIR / f"{name}.wav"
        if not path.exists():
            samples, rate = synthesize(notes)
            write_wav(path, samples, rate)


# wx.adv.Sound async play needs the Sound object alive while playing;
# stash recent ones so they don't get garbage-collected mid-play.
_live_sounds = []

# Runtime toggles. Sound + Pause default off and reset each launch (so
# a paused / muted app doesn't surprise you on relaunch). Auto-breeding
# defaults ON and persists in state — players expect a cozy life sim to
# do its life-sim thing while they're away. Off-by-default meant new
# players never saw births until they hunted down a Tools menu toggle,
# which broke the whole "leave it running and check in later" promise.
SOUND_MUTED = False
def play_sound(name):
    if SOUND_MUTED:
        return
    path = SOUNDS_DIR / f"{name}.wav"
    if not path.exists():
        return
    sound = wx.adv.Sound(str(path))
    if not sound.IsOk():
        return
    sound.Play(wx.adv.SOUND_ASYNC)
    _live_sounds.append(sound)
    if len(_live_sounds) > 8:
        _live_sounds.pop(0)


def set_muted(on):
    """Set the mute flag. The UI's mute toggle calls this rather than
    reassigning SOUND_MUTED directly, so the flag and its only reader
    (play_sound) stay in one module once sound is split out."""
    global SOUND_MUTED
    SOUND_MUTED = bool(on)




# ===== NVDA controller client integration =====
# NVDA ships nvdaControllerClient(32|64).dll. Loading it via ctypes lets us
# push announcements directly to the screen reader, which is much more
# reliable than relying on status-bar or text-control change events.

@functools.lru_cache(maxsize=None)
def _nvda():
    """NVDA's own library, looked for once; None when there isn't one."""
    primary = "nvdaControllerClient%d.dll" % (struct.calcsize("P") * 8)
    candidates = [
        str(PROJECT_DIR / "lib" / primary),
        str(PROJECT_DIR / primary),
        primary,
        str(Path(r"C:\Program Files (x86)\NVDA") / primary),
        str(Path(r"C:\Program Files\NVDA") / primary),
    ]
    for path in candidates:
        try:
            lib = ctypes.windll.LoadLibrary(path)
            lib.nvdaController_speakText.argtypes = [ctypes.c_wchar_p]
            return lib
        except (OSError, AttributeError):
            continue
    return None


def nvda_available():
    try:
        return bool(_nvda()) and _nvda().nvdaController_testIfRunning() == 0
    except OSError:
        return False


def _voiceover_speak(text):
    """What a Mac program does instead: post an announcement, and VoiceOver reads
    it if it's on. Nothing happens if it isn't. Needs pyobjc, which the packed
    Mac copy carries; without it the words are still in the transcript."""
    try:
        import AppKit
    except ImportError:
        return False
    AppKit.NSAccessibilityPostNotificationWithUserInfo(
        AppKit.NSApp.mainWindow() or AppKit.NSApp,
        AppKit.NSAccessibilityAnnouncementRequestedNotification,
        {AppKit.NSAccessibilityAnnouncementKey: text,
         AppKit.NSAccessibilityPriorityKey: AppKit.NSAccessibilityPriorityHigh})
    return True


def nvda_speak(text):
    if sys.platform == "darwin":
        return _voiceover_speak(text)
    if not nvda_available():
        return False
    try:
        _nvda().nvdaController_speakText(text)
        return True
    except OSError:
        return False


# ===== UI =====
