"""The park's dials can be read and turned by typing.

Every one of these could be turned in the retired wxPython Settings dialog.
When that window went, nothing replaced it: there is no settings verb and
`apply_settings` was never called from the typing layer, so the only way to
change any of them was hand-editing JSON inside a save.

Worse, they were unREADABLE. "lifecycle_pace: 4.0" tells you nothing about your
park, and a dial you can't read is worse than one you can't turn -- you can't
tell whether it's the thing that's wrong.

Run:  python dev/settings_smoke.py
"""

import atexit
import json
import pathlib
import shutil
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_play as P        # noqa: E402
import tff_engine as E      # noqa: E402
import tff_vocab            # noqa: E402
import tff_room_author as RA  # noqa: E402

_fails = []


def check(cond, label, sample=""):
    print(("  PASS  " if cond else "  FAIL  ") + label
          + (("  (got: %r)" % sample) if not cond and sample else ""))
    if not cond:
        _fails.append(label)


_tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_settings_"))
atexit.register(shutil.rmtree, _tmp, ignore_errors=True)
_ud = _tmp / "user_data"
_td, _ty = _ud / "text", _ud / "types"
shutil.copytree(ROOT / "assets" / "types", _ty)
shutil.copytree(ROOT / "assets" / "text", _td)
E.USER_DATA_DIR, E.TEXT_DIR, E.TYPES_DIR = _ud, _td, _ty
E.SPECIES_DIR, E.ROOM_TYPES_DIR = _ty / "species", _ty / "room_types"
RA.ROOM_TYPES_DIR, RA.SPECIES_DIR = _ty / "room_types", _ty / "species"

SAVE = str(_tmp / "park.json")


def C(text):
    return P.command(SAVE, text, who="the keeper")


def saved(key):
    return json.load(open(SAVE, encoding="utf-8")).get("settings", {}).get(key)


C("look")

print("Reading them:")
_view = C("settings")
check("how fast life goes" in _view, "a bare 'settings' answers", _view[:60])
check("4x" in _view and "SLOWER" in _view,
      "...and says what a value MEANS, not just the number", _view[:80])
check("wild" in _view, "the emigration dial is among the everyday ones")

# Cog-acc: thirty dials read aloud at once is the wall the roll-call cap exists
# to prevent. Everyday ones by default; the rest on request.
_short, _long = len(_view.splitlines()), len(C("settings all").splitlines())
check(_short < _long, "the short list really is shorter than 'settings all'",
      "%d vs %d" % (_short, _long))
check(_short <= 14, "...and the short one stays readable", str(_short))

print("\nTurning them:")
C("change how fast life goes")
_r = C("2")
check(saved("lifecycle_pace") == 2.0, "asked-then-answered lands on the save",
      str(saved("lifecycle_pace")))
check("2x" in _r, "...and says back what it now means", _r[:60])

C("change chance an old one leaves for the wild to 12%")
check(abs((saved("wild_emigration_chance") or 0) - 0.12) < 1e-9,
      "one-liner form works too, and a percentage is understood",
      str(saved("wild_emigration_chance")))

C("change rest between litters to 3 days")
check(saved("breed_cooldown_seconds") == 259200,
      "a duration is read in plain time", str(saved("breed_cooldown_seconds")))

print("\nRefusing rather than guessing:")
_before = saved("lifecycle_pace")
check("number" in C("change how fast life goes to nonsense").lower(),
      "a value it can't read is refused")
check(saved("lifecycle_pace") == _before,
      "...and nothing is changed by a refusal")
check("0%" in C("change chance a breeding tries succeeds to 300%")
      or "between" in C("change chance a breeding tries succeeds to 300%").lower(),
      "a chance beyond 100% is refused")
C("change biggest litter")
check("as it was" in C("done").lower(), "'done' backs out with nothing changed")

print("\nA name you TEACH for a dial works:")
# settings.txt is no longer seeded (words back in code, 7 Dec 2026); a name
# taught in play is still saved there and still understood.
C("teach speed = how fast life goes")
C("change speed to 3")
check(saved("lifecycle_pace") == 3.0,
      "a taught name changes the dial like the shipped one", str(saved("lifecycle_pace")))

# Positive control: if the value formatter were a plain str() the two "says
# what it means" checks above would pass on the raw number for `count` dials
# and prove nothing about the ones that matter.
check(P._setting_value_words("lifecycle_pace", 4.0)
      != P._setting_value_words("max_babies", 4.0),
      "positive control: a scale and a count are not shown the same way")

print("")
print("A species' own life stages:")
import tff_species_author as SA


def _cat(key):
    return json.load(open(_ty / "species" / "cat.json", encoding="utf-8"))[key]


C("edit cat")
_shown = C("how they grow")
check("then elder" in _shown, "'how they grow' shows the real stages in plain time",
      _shown[:70])
check("then elder" in _shown and "however you set it" not in _shown,
      "...not the placeholder that answered nothing")
C("done")

# The data loss. Pace used to re-derive from the GENERIC preset, so setting a
# cat to 'slow' replaced the cat's timings with somebody else's doubled: elder
# 72,000 -> 432,000, starter age 25,920 -> 3,600. A shipped or hand-tuned
# species lost its character to one word, silently, while the editor showed
# "however you set it" as the current value.
import tff_stages                                     # noqa: E402


def _times():
    """Every length in a cat's life: each stage's, and the ones beside them."""
    return dict({k: _cat(k) for k in SA._PACE_SCALED_KEYS},
                **{s["key"]: s["seconds"] for s in tff_stages.stages_of(json.load(
                    open(_ty / "species" / "cat.json", encoding="utf-8")))
                   if s["seconds"]})


_before = _times()
C("edit cat"); C("how they grow"); C("slow"); C("done")
_after = _times()
check(all(abs(_after[k] / _before[k] - 2.0) < 0.01 for k in _before),
      "'slow' doubles the species' OWN stages, every one of them")
_preset = {s["key"]: s["seconds"] for s in SA.NEW_SPECIES_DEFAULTS["stages"]}
check(_after["adult"] != _preset["adult"] * 2,
      "...and does NOT land on the generic preset, which is the old bug")
check(_before["adult"] != _preset["adult"],
      "positive control: how long a cat is an adult differs from the preset")

C("edit cat"); C("when they grow up"); C("adult"); C("how long it lasts")
C("5 days"); C("done")
check(_times()["adult"] == 432000,
      "a single stage can be set in plain time", str(_times()))
C("edit cat"); C("rest between litters")
_bad = C("bananas")
C("done")
check("length of time" in _bad.lower(),
      "...and something that isn't a time is refused", _bad[:60])

print("\n" + "=" * 48)
if _fails:
    print("FAILED: %d check(s): %s" % (len(_fails), _fails))
    sys.exit(1)
print("ALL PASS -- the park's dials can be read and turned.")
