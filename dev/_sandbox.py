"""_sandbox - point a smoke test at a throwaway copy of the game's content.

Not a test. A helper every smoke should call before it touches the engine.

WHY THIS EXISTS (2026-07-28): fifteen of the twenty-eight smokes ran against the
REAL `user_data/`. Running the suite therefore reached into the keeper's live park:
it seeded and topped-up their word files, and -- because `user_data/text/_shipped/`
did not exist yet -- it consumed the ONE-TIME creation of the top-up baseline.
The baseline's cautious branch records what's shipped and delivers nothing, so
five of their word files were left permanently missing entries the game ships
(`give`/`gift`, the creation leads, the going phrases, the answer padding, and
the village/den view words). They still WORKED -- the code defaults merge with
the file -- but they could no longer see or turn them off, which is the exact
harm the whole park_words design exists to prevent.

Nothing about that was a fluke. A smoke that forgets to redirect is silent: it
passes, and the damage lands somewhere the tests never look. So the fix is one
shared call, not fifteen copies of the same setup drifting apart.

Usage -- as early as possible, before the engine loads any content:

    import sys, pathlib
    ROOT = pathlib.Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "dev"))
    import _sandbox
    _sandbox.install()

Safe to call twice (the second call is a no-op). Cleans up at exit.
"""

import atexit
import os
import pathlib
import shutil
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
_installed = None


def install():
    """Redirect every content path onto a throwaway copy of assets/.

    Returns the temp user_data path. After this call, nothing the engine, the
    text layer, or the two authoring modules read or write can reach the real
    player's user_data -- including park_words, which is resolved through
    tff_engine.TEXT_DIR and so follows automatically.
    """
    global _installed
    if _installed is not None:
        return _installed

    sys.path.insert(0, str(ROOT))
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_smoke_sandbox_"))
    atexit.register(shutil.rmtree, tmp, ignore_errors=True)
    ud = tmp / "user_data"
    td, ty = ud / "text", ud / "types"
    shutil.copytree(ROOT / "assets" / "types", ty)
    shutil.copytree(ROOT / "assets" / "text", td)

    # A CHILD process can't inherit any of the rebinding below -- it works its
    # own paths out from its own __file__ and finds the real park. One smoke
    # starts a real server that way, and it quietly rewrote 158 files in the
    # keeper's user_data while the suite reported itself sandboxed. An
    # environment variable is the one redirect a child does inherit; the engine
    # reads TFF_USER_DATA at import. Set before anything is spawned.
    os.environ["TFF_USER_DATA"] = str(ud)

    import tff_engine
    tff_engine.USER_DATA_DIR = ud
    tff_engine.TEXT_DIR = td
    tff_engine.TYPES_DIR = ty
    tff_engine.SPECIES_DIR = ty / "species"
    tff_engine.ROOM_TYPES_DIR = ty / "room_types"
    # ...and the default SAVE. Not part of user_data, and so not covered by
    # anything above -- but `state.json` in the project root is where a SOLO
    # game lives, and twelve smokes write straight to tff_engine.STATE_FILE.
    # Running the suite therefore overwrote a real solo park with a test one,
    # silently, every time. The mtime check that guards this rule only ever
    # looked inside user_data, so it reported the suite clean while it did it.
    tff_engine.STATE_FILE = tmp / "state.json"

    # The two authoring modules bind their dirs BY VALUE at import, so they need
    # rebinding by name rather than following tff_engine. Only if already
    # imported -- importing them here would pull wx into a headless smoke.
    for mod, attrs in (
        ("tff_room_author", ("ROOM_TYPES_DIR", "SPECIES_DIR")),
        ("tff_species_author", ("SPECIES_DIR", "TEXT_DIR")),
    ):
        m = sys.modules.get(mod)
        if m is None:
            continue
        for a in attrs:
            setattr(m, a, {"ROOM_TYPES_DIR": ty / "room_types",
                           "SPECIES_DIR": ty / "species",
                           "TEXT_DIR": td}[a])

    _installed = ud
    return ud


def rebind_authors():
    """Re-apply the author-module redirects after a late import of either one.

    `install()` can only fix a module that already exists; a smoke that imports
    tff_species_author afterwards gets the real dirs back. Call this once the
    imports are done if the smoke authors species or room types.
    """
    if _installed is None:
        return
    ud = _installed
    td, ty = ud / "text", ud / "types"
    for mod, vals in (
        ("tff_room_author", {"ROOM_TYPES_DIR": ty / "room_types",
                             "SPECIES_DIR": ty / "species"}),
        ("tff_species_author", {"SPECIES_DIR": ty / "species", "TEXT_DIR": td}),
    ):
        m = sys.modules.get(mod)
        if m is not None:
            for k, v in vals.items():
                setattr(m, k, v)


def save_path(name="park.json"):
    """A throwaway save inside the sandbox, so saves don't litter either."""
    return str((_installed or install()).parent / name)


_quieted = False


def quiet_windows():
    """Stop a wx smoke from putting a window on the user's actual desktop.

    Constructing a top-level wx window makes a real HWND. `LauncherDialog`
    then calls `SetFocus()` on a control in its __init__, and the result is a
    dialog that reports IsShown() == False but IsActive() == True, sitting at
    (68, 44) -- i.e. a window that flashes up over whatever the user is doing
    and takes the keyboard with it. For a screen-reader user that means NVDA
    abandons their work to read a test dialog.

    Two things, both no-ops for what the smokes actually check (that windows
    BUILD and their show/hide logic runs):
      * SetFocus becomes a no-op -- nothing in a headless build needs focus;
      * new top-level windows are born far off-screen.

    Call it after `import wx` and before constructing anything. Idempotent.
    """
    global _quieted
    if _quieted:
        return
    try:
        import wx
    except ImportError:
        return
    _quieted = True
    OFFSCREEN = (-32000, -32000)

    wx.Window.SetFocus = lambda self: None

    for cls in (wx.Dialog, wx.Frame):
        _orig = cls.__init__

        def _init(self, *a, __orig=_orig, **kw):
            if "pos" not in kw and len(a) < 4:
                kw["pos"] = wx.Point(*OFFSCREEN)
            __orig(self, *a, **kw)
            try:
                self.SetPosition(wx.Point(*OFFSCREEN))
            except Exception:
                pass
        cls.__init__ = _init

def swap_list(say, field, drop, add):
    """Change a list the way a player does: one added, one taken away at a time.
    Returns the last reply. (Until 23 Dec 2026 'instead a, b' did it in one.)"""
    say(field)
    said = ""
    for one in add:
        said = say("add " + one)
    for one in drop:
        said = say("remove " + one)
    return said


def village_pair(state, species_id):
    """A grown female and male of one kind in the village, to start a check."""
    import tff_engine as E
    pair = [E.new_creature(species_id, sex) for sex in "FM"]
    state.setdefault("village", []).extend(pair)
    return pair


def old_at(species):
    """How old an animal is when it goes into the last of its stages."""
    import tff_engine
    import tff_stages
    return sum(s["seconds"] for s in tff_stages.stages_of(
        tff_engine.SPECIES_DATA[species]["spec"]))
