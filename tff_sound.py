"""
Time for Family -- sound generation + NVDA speech (the presentation's voice).

Synthesises the chime .wav files on first run, plays them, and pushes
announcements to the screen reader: NVDA via its controller DLL, VoiceOver on a
Mac, Orca on Linux. Imported by
the UI modules. The mute flag lives here with its only reader (play_sound);
the UI toggles it through set_muted()/is_muted().
"""

import ctypes
import functools
import math
import shutil
import struct
import subprocess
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
    def heard(t, freq, offset):
        # per-note envelope: quick attack, slower decay, prevents clicks
        env = min(1.0, (t - offset) * 30.0,
                  (total_duration - offset - (t - offset)) * 8.0)
        return volume * env * math.sin(2.0 * math.pi * freq * (t - offset))
    return [int(max(-1.0, min(1.0, sum(
        heard(i / sample_rate, freq, offset) for freq, offset in notes
        if 0 <= i / sample_rate - offset < total_duration - offset))) * 32767)
        for i in range(int(total_duration * sample_rate))], sample_rate


def write_wav(path, samples, sample_rate):
    with wave.open(str(path), "wb") as wf:
        wf.setparams((1, 2, sample_rate, 0, "NONE", None))
        wf.writeframes(struct.pack(f"<{len(samples)}h", *samples))


def ensure_sounds():
    SOUNDS_DIR.mkdir(parents=True, exist_ok=True)
    for name, notes in SOUND_RECIPES.items():
        path = SOUNDS_DIR / f"{name}.wav"
        if not path.exists():
            write_wav(path, *synthesize(notes))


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
    path = SOUNDS_DIR / f"{name}.wav"
    if SOUND_MUTED or not path.exists():
        return
    # wx's own player on Linux reads one strict kind of .wav, not the keeper's
    # recordings, and says so in a box on top of the game that has to be found
    # and closed before anything else works. So: whichever player the computer
    # has ("true" is the command that does nothing).
    if "gtk3" in wx.PlatformInfo:
        subprocess.Popen(
            [shutil.which("pw-play") or shutil.which("paplay")
             or shutil.which("aplay") or "true", str(path)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return
    sound = wx.adv.Sound(str(path))
    if not sound.IsOk():
        return
    sound.Play(wx.adv.SOUND_ASYNC)
    _live_sounds.append(sound)
    del _live_sounds[:-8]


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
    for path in (
            str(PROJECT_DIR / "lib" / primary),
            str(PROJECT_DIR / primary),
            primary,
            str(Path(r"C:\Program Files (x86)\NVDA") / primary),
            str(Path(r"C:\Program Files\NVDA") / primary)):
        try:
            lib = ctypes.windll.LoadLibrary(path)
            lib.nvdaController_speakText.argtypes = [ctypes.c_wchar_p]
            return lib
        except (OSError, AttributeError):
            continue
    return None


def _voiceover_speak(text):
    """What a Mac program does instead: post an announcement, and VoiceOver reads
    it if it's on. Nothing happens if it isn't. Needs pyobjc, which the packed
    Mac copy carries; without it the words are still in the transcript."""
    try:
        import AppKit
    except ImportError:
        return
    AppKit.NSAccessibilityPostNotificationWithUserInfo(
        AppKit.NSApp.mainWindow() or AppKit.NSApp,
        AppKit.NSAccessibilityAnnouncementRequestedNotification,
        {AppKit.NSAccessibilityAnnouncementKey: text,
         AppKit.NSAccessibilityPriorityKey: AppKit.NSAccessibilityPriorityHigh})


@functools.lru_cache(maxsize=None)
def _gtk():
    """The library wx is drawing with on Linux. Asked directly, so there's
    nothing more to install."""
    gtk = ctypes.CDLL("libgtk-3.so.0")
    gtk.gtk_widget_get_accessible.restype = gtk.gtk_bin_get_child.restype = (
        ctypes.c_void_p)
    gtk.atk_object_get_type.restype = ctypes.c_size_t
    return gtk


def _orca_sees(window, inside=False):
    """What stands for this window to a Linux screen reader. A box of many lines
    is a scrolling frame with the real one `inside`."""
    widget = ctypes.c_void_p(int(window.GetGtkWidget()))
    if inside:
        widget = ctypes.c_void_p(_gtk().gtk_bin_get_child(widget))
    return ctypes.c_void_p(_gtk().gtk_widget_get_accessible(widget))


def _orca_speak(text):
    # 'notification' is since ATK 2.50, and 'announcement' the one before it.
    _gtk().g_signal_emit_by_name(
        _orca_sees(wx.GetApp().GetTopWindow()),
        b"notification" if _gtk().g_signal_lookup(
            b"notification", ctypes.c_size_t(_gtk().atk_object_get_type()))
        else b"announcement",
        ctypes.c_char_p(text.encode("utf-8")), ctypes.c_int(2))


def name_box(box):
    """Tell the screen reader what a text box is for: whatever SetName said.

    NVDA works it out from the words in front of the box. Nothing does that on
    Linux, where every box was just "text", or can be counted on to on a Mac."""
    if "gtk3" in wx.PlatformInfo:
        _gtk().atk_object_set_name(_orca_sees(box, box.IsMultiLine()),
                                   box.GetName().encode("utf-8"))
        # Or Orca reads a tooltip out in full each time you land on the box.
        _gtk().atk_object_set_description(
            _orca_sees(box, box.IsMultiLine()), b"")
    elif sys.platform == "darwin":
        import objc
        view = objc.objc_object(c_void_p=box.GetHandle())
        (view.documentView() if box.IsMultiLine() else view
         ).setAccessibilityLabel_(box.GetName())


def nvda_speak(text):
    """Say it through whichever screen reader this kind of computer has."""
    if "gtk3" in wx.PlatformInfo:
        return _orca_speak(text)
    if sys.platform == "darwin":
        return _voiceover_speak(text)
    try:
        return (bool(_nvda()) and _nvda().nvdaController_testIfRunning() == 0
                and _nvda().nvdaController_speakText(text) == 0)
    except OSError:
        return False


# ===== UI =====
