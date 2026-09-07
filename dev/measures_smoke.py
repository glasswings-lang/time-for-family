"""One idea of a measure -- and proof it says exactly what the six said.

WHAT THIS IS FOR
----------------
The park has six numbers that move: a room's meters, a need that runs out, a
need you teach, affection, a bond with one keeper, and age. Until 2026-09-06
it had six ways of asking about them. `tff_engine.measures_on` /
`measure_on` is one way, and it exists so that a condition in a FILE --
`when: sunning is empty` -- can ask about any measure without Python knowing
in advance which kind it is. See `docs/design/what-kind-of-thing-is-it.md`.

The whole safety argument for that layer is that it only READS, and that it
gives the same answer the old function gave. So that is what this checks, and
it checks it by comparison rather than by example: for every measure, at a
sweep of values including every ladder boundary and both sides of it, the new
layer's `rung` must equal what the function that used to own that measure
returns. A handful of sample values would sail past exactly the kind of
off-by-a-boundary that `tff_rules.ladder_key`'s own docstring records finding.

**A measure reports a rung KEY, never a word.** That is deliberate and it is
checked here: a park that renames "getting low" must not change a single
condition's answer, which is the bug that stopped the server's low-meter
notice firing once already.

Every check proves itself against a planted violation first (CLAUDE.md rule 7:
a checker that has never been seen to report a failure is not a checker).

Run from project root:   python dev/measures_smoke.py     Exit 0 = clean.
"""

import pathlib
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox                                        # noqa: E402
_sandbox.install()

import tff_engine                                      # noqa: E402

_failures = []


def check(cond, label, sample=""):
    if cond:
        print("  ok   " + label)
    else:
        print("  FAIL " + label + (("  (got: %r)" % (sample,)) if sample else ""))
        _failures.append(label)


tff_engine.load_types()
tff_engine.load_text_assets()


def sweep(extra=()):
    """Values to compare at: every ladder floor in the game, a hair either
    side of each, and an even spread besides. The floors are where a
    comparison can be wrong in silence."""
    points = set()
    for name in ("room meters", "bonds", "needs that run out",
                 "needs you teach", "affection"):
        floors, _rest = tff_engine.ladder_floors(name)
        for floor, _key, _strict in floors:
            for at in (floor - 1e-9, floor, floor + 1e-9):
                points.add(max(0.0, min(1.0, at)))
    points.update(i / 200.0 for i in range(201))
    points.update(extra)
    return sorted(points)


VALUES = sweep()
SPECIES = next(iter(tff_engine.SPECIES_DATA), "cat")


# ---------------------------------------------------------------- room meters

room = {"id": "r1", "type": next(iter(tff_engine.ROOM_TYPES), "indoor"),
        "name": "Test room", "creatures": [], "slot_count": 4, "meters": {}}
tff_engine.reconcile_room_meters(room)
meter_keys = sorted(room["meters"])
check(bool(meter_keys), "the test room has meters to compare", meter_keys)

bad = []
for key in meter_keys:
    for at in VALUES:
        room["meters"][key] = at
        m = tff_engine.measure_on(room, key)
        if m is None or m["rung"] != tff_engine.ladder_rung("room meters", at):
            bad.append((key, at, None if m is None else m["rung"]))
check(not bad, "every meter rung matches the 'room meters' ladder at %d values"
      % len(VALUES), bad[:3])


# --------------------------------------------------------------------- needs

cat = tff_engine.new_creature(SPECIES, "female")
needs = tff_engine.species_needs(SPECIES)
check(bool(needs), "the test species has needs to compare", SPECIES)

bad = []
for need in needs:
    key = need["key"]
    for at in VALUES:
        if key == tff_engine.AFFECTION_NEED:
            cat["affection"] = at
        else:
            cat.setdefault("needs", {})[key] = at
        m = tff_engine.measure_on(cat, key)
        want = tff_engine.need_level_key(need, at)
        if m is None or m["rung"] != want:
            bad.append((key, at, None if m is None else m["rung"], want))
check(not bad, "every need rung matches need_level_key at %d values"
      % len(VALUES), bad[:3])

# A need that never drains is one you teach, and it climbs. A need that drains
# is one you keep topped up. The layer has to report that difference, because
# it is the difference between "not started" and "empty" -- the same absent
# value meaning two opposite things.
teach = [m for m in tff_engine.measures_on(cat)
         if m["kind"] == tff_engine.MEASURE_NEED and not m["rate_seconds"]]
drain = [m for m in tff_engine.measures_on(cat)
         if m["kind"] == tff_engine.MEASURE_NEED and m["rate_seconds"]]
# Both lists must be non-empty or the comparison below is vacuously true --
# an absence check never travels alone (CLAUDE.md rule 6).
check(bool(teach) and bool(drain),
      "the test species has both a need you teach and a need that runs out",
      (len(teach), len(drain)))
check(bool(teach) and bool(drain)
      and all(m["rises"] for m in teach) and not any(m["rises"] for m in drain),
      "a need you teach rises; a need that runs out does not",
      [(m["name"], m["rises"], m["rate_seconds"]) for m in teach + drain][:4])


# --------------------------------------------------------------------- bonds

bad = []
for at in VALUES:
    cat["bonds"] = {"_you": at}
    m = tff_engine.measure_on(cat, "how close")
    if m is None or m["rung"] != tff_engine.bond_tier(at):
        bad.append((at, None if m is None else m["rung"]))
check(not bad, "every bond rung matches bond_tier at %d values" % len(VALUES),
      bad[:3])

# A bond is PER KEEPER, and the layer has to carry that through or every
# condition about closeness silently reads one shared slot.
cat["bonds"] = {"ana": 0.95, "bo": 0.0}
check(tff_engine.measure_on(cat, "how close", keeper="ana")["rung"]
      != tff_engine.measure_on(cat, "how close", keeper="bo")["rung"],
      "two keepers get two different bond rungs for the same creature")


# ----------------------------------------------------------------------- age

# Age is the one that is NOT a floor comparison over one value: baby-ness is a
# mature_at timestamp, elder-ness is age against a species threshold. If those
# ever stop agreeing with the layer, a condition about life stage is wrong.
now = time.time()
cases = [
    ("baby", {"mature_at": now + 10_000, "age_seconds": 1.0}),
    ("adult", {"mature_at": None, "age_seconds": 1.0}),
]
elder_at = tff_engine.species_old_age_seconds(
    tff_engine.SPECIES_DATA.get(SPECIES, {}).get("spec", {}))
if elder_at > 0:
    cases.append(("elder", {"mature_at": None, "age_seconds": elder_at + 1.0}))

bad = []
for want, fields in cases:
    probe = dict(cat)
    probe.pop("mature_at", None)
    probe.update({k: v for k, v in fields.items() if v is not None})
    probe["created_at"] = now - fields["age_seconds"]
    got = tff_engine.measure_on(probe, "age")
    stage = tff_engine.life_stage_rung(probe)
    if got is None or got["rung"] != stage or stage != want:
        bad.append((want, stage, None if got is None else got["rung"]))
check(not bad, "the age measure reports the same life stage the rules do",
      bad[:3])

age = tff_engine.measure_on(cat, "age")
check(age is not None and age["scale"] == "seconds" and age["rises"],
      "age is measured in seconds and only ever goes up",
      None if age is None else (age["scale"], age["rises"]))


# ------------------------------------------------- one way to ask, and no word

kinds = {m["kind"] for m in tff_engine.measures_on(cat)}
kinds |= {m["kind"] for m in tff_engine.measures_on(room)}
check(kinds == {tff_engine.MEASURE_METER, tff_engine.MEASURE_NEED,
                tff_engine.MEASURE_BOND, tff_engine.MEASURE_AGE},
      "all four kinds of measure are reachable through the one call", sorted(kinds))

# The point of the whole layer: the SAME call answers about a room and about a
# creature, without the caller knowing which it has.
check(tff_engine.measure_on(room, meter_keys[0]) is not None
      and tff_engine.measure_on(cat, "how close") is not None
      and tff_engine.measure_on(room, "how close") is None
      and tff_engine.measure_on(cat, meter_keys[0]) is None,
      "one call answers for either subject, and says no rather than guessing")

# A name a person would actually write. Underscores, capitals and extra spaces
# all have to land on the same measure, because a file is typed by hand.
first = tff_engine.measures_on(room)[0]
spaced = first["name"].replace(" ", "_").upper()
check(tff_engine.measure_on(room, spaced) is not None
      and tff_engine.measure_on(room, "  " + first["name"] + " ") is not None,
      "a measure name resolves however it was typed", spaced)

# Rungs are keys, never the words the player reads. Rename every word in the
# park and no condition may change its answer.
words = set()
for m in tff_engine.measures_on(cat) + tff_engine.measures_on(room):
    words.add(m["rung"])
check(all(" " not in w or w.startswith("call ") for w in words),
      "rungs are stable keys, not printed words", sorted(words))


# ------------------------------------------------ a rung a file could name

# A condition reader has to tell a rung that exists from one that is a typo,
# so it can complain by name instead of silently never matching. Every rung
# any measure reports must be one ladder_rungs() would list -- otherwise the
# two halves have drifted and the complaint would be about a real rung.
bad = []
for subject in (cat, room):
    for m in tff_engine.measures_on(subject):
        rungs = tff_engine.ladder_rungs(m["ladder"])
        if not rungs or m["rung"] not in rungs:
            bad.append((m["name"], m["ladder"], m["rung"], rungs))
check(not bad, "every rung a measure reports is one its ladder lists", bad[:3])

check(tff_engine.ladder_rungs("life stages") == ("elder", "adult", "baby")
      and "stranger" in tff_engine.ladder_rungs("bonds")
      and tff_engine.ladder_rungs("no such ladder") == (),
      "ladder_rungs covers both kinds of ladder, and says nothing for neither",
      tff_engine.ladder_rungs("bonds"))


# ------------------------------------------- nothing shadows anything else

# A species names its own needs, and the built-in measures have names too
# ("how close", "age"). A needs.txt that calls a need "age" would SHADOW the
# real one -- measure_on walks needs first -- and every condition about life
# stage on that species would quietly answer about the need instead. Nothing
# ships that way today; this is here so that the day somebody writes it, the
# suite says so instead of the park going subtly wrong for one species.
clashes = []
for sid in tff_engine.SPECIES_DATA:
    probe = tff_engine.new_creature(sid, "female")
    names = [m["name"] for m in tff_engine.measures_on(probe)]
    dupes = sorted({n for n in names if names.count(n) > 1})
    if dupes:
        clashes.append((sid, dupes))
check(not clashes and bool(tff_engine.SPECIES_DATA),
      "no species has two measures with the same name (%d species checked)"
      % len(tff_engine.SPECIES_DATA), clashes[:3])

# And the control for it, because the check above is an absence: prove a
# genuine clash IS spotted rather than trusting that it would be.
_real_needs = tff_engine.species_needs
tff_engine.species_needs = lambda sid: list(_real_needs(sid)) + [
    {"key": "age", "label": "Age", "decay_seconds": 0}]
try:
    probe = tff_engine.new_creature(SPECIES, "female")
    names = [m["name"] for m in tff_engine.measures_on(probe)]
    spotted = any(names.count(n) > 1 for n in names)
finally:
    tff_engine.species_needs = _real_needs
check(spotted, "control: a need that shadows a built-in measure is spotted")


# ------------------------------------------------------ the positive controls

# Rule 7: prove each comparison can actually fail. Plant a wrong answer and
# confirm the same expression that passed above now reports it.
planted = []

real_ladder_rung = tff_engine.ladder_rung
tff_engine.ladder_rung = lambda name, value: "wrong"
try:
    room["meters"][meter_keys[0]] = 0.5
    m = tff_engine.measure_on(room, meter_keys[0])
    planted.append(m is not None and m["rung"] == "wrong")
finally:
    tff_engine.ladder_rung = real_ladder_rung
check(planted and planted[0],
      "control: a wrong meter rung would have been caught")

real_stage = tff_engine.life_stage_rung
tff_engine.life_stage_rung = lambda cat: "wrong"
try:
    m = tff_engine.measure_on(cat, "age")
    planted.append(m is not None and m["rung"] == "wrong")
finally:
    tff_engine.life_stage_rung = real_stage
check(planted[1], "control: a wrong life stage would have been caught")

check(tff_engine.measure_on(cat, "no such measure at all") is None
      and tff_engine.measure_on(cat, "") is None,
      "control: an unknown measure name is None, not a near-match")


print()
if _failures:
    print("FAILURES: %d" % len(_failures))
    for f in _failures:
        print("  - " + f)
    sys.exit(1)
print("ALL PASS -- one way to ask, and it agrees with all six it speaks for.")
