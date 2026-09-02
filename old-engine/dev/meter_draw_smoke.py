"""meter_draw_smoke - a room's care runs down at the speed of who lives in it.

    "We needs per-species metering anyway, cause snails for example have
     different needs than fish."

    Sorrel, on the AI room: the capacity is "opaque, at best".

Both were pointing at the same thing. A room's meters drained at one fixed rate
whatever was in it: four fish clouded the water at exactly the speed three
thousand did, and a room's slot count had no relationship to what it could
actually sustain. The meters were a clock, not a measurement.

Now the rate follows the residents -- how many there are, and what they are,
via the species' `meter_draw`.

WHAT THIS FILE GUARDS, in order of how much it matters:

  1. NOBODY'S PARK GETS HARSHER. This is the one that could hurt a real player.
     The scale is set so a FULL room of ordinary appetites drains at exactly
     the rate its room type has always described; everything below capacity now
     drains slower than it used to, and an empty room doesn't drain at all. If
     this check ever fails, someone opens their game to empty meters and
     animals that can't breed, through no fault of their own.
  2. More of them uses more. Fewer uses less. That's the whole feature.
  3. A hungry species uses more than an easy one in the same room, and a
     species that says nothing is an ordinary appetite -- so every existing
     critter behaves exactly as it did.
  4. Per-meter draw works, because a shoal clouds the WATER without eating more
     hay, and an AI's power and heat aren't the same number.
  5. The two decay loops agree. There are two copies -- the engine's catch-up
     and the server's heartbeat -- and a park where the meters mean one thing
     while you're playing and another while you're away is worse than either.

Run from the project root:   python dev/meter_draw_smoke.py
Sandboxed. Exit 0 = clean.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine as E  # noqa: E402
import tff_server as S  # noqa: E402

_failures = []
HOUR = 3600.0


def check(ok, label, got=""):
    print(("  PASS  " if ok else "  FAIL  ") + label
          + (f"  (got: {got})" if got and not ok else ""))
    if not ok:
        _failures.append(label)


def room(n_by_species, slots, meters=("food",)):
    creatures = []
    for sid, n in n_by_species.items():
        for i in range(n):
            creatures.append({"id": "%s%d" % (sid, i), "name": "X%s%d" % (sid, i),
                              "species": sid, "sex": "F", "pair_id": None,
                              "age_seconds": 10.0, "affection": 0.5})
    return {"id": "r1", "name": "Room", "type": "indoor", "creatures": creatures,
            "slot_count": slots, "meters": {m: 1.0 for m in meters}}


def drained(r, seconds=HOUR, meter="food"):
    """How far `meter` fell over `seconds`, through the engine's own catch-up."""
    st = {"rooms": [r], "village": [], "den": [], "expecting": [],
          "last_tick": E.time.time() - seconds}
    E.apply_elapsed_time(st)
    return 1.0 - st["rooms"][0]["meters"][meter]


def main():
    E.load_types()
    E.load_text_assets()
    # One meter, one known rate, so every number below is comparable.
    E.SETTINGS["full_decay_seconds"] = int(HOUR)
    E.ROOM_TYPES.setdefault("indoor", {})["meters"] = [
        {"key": "food", "label": "food", "decay_seconds": int(HOUR)},
        {"key": "water", "label": "water", "decay_seconds": int(HOUR)},
    ]

    # ---- 1. a full room is EXACTLY what it always was -------------------
    full = drained(room({"cat": 4}, slots=4))
    check(abs(full - 1.0) < 0.01,
          "a full room of ordinary appetites drains at the rate it always did",
          "%.3f of the meter in an hour, wanted 1.0" % full)

    # ...and nothing anywhere drains FASTER than that old fixed rate unless a
    # modder deliberately said their creature is hungry. This is the check that
    # protects a real park from waking up empty.
    for label, r in (("half full", room({"cat": 2}, slots=4)),
                     ("nearly empty", room({"cat": 1}, slots=8)),
                     ("a big sparse room", room({"cat": 40}, slots=5000))):
        d = drained(r)
        check(d <= full + 0.001,
              "%s never drains faster than before" % label,
              "%.3f vs the old %.3f" % (d, full))

    # ---- 2. more of them uses more --------------------------------------
    few = drained(room({"cat": 2}, slots=20))
    many = drained(room({"cat": 10}, slots=20))
    check(many > few * 4, "ten of them use much more than two",
          "%.3f vs %.3f" % (many, few))
    check(abs(many - few * 5) < 0.01, "and in proportion to how many there are",
          "%.4f vs %.4f" % (many, few * 5))
    check(drained(room({"cat": 20}, slots=20)) > 0.0
          and drained(room({}, slots=20)) == 0.0,
          "an empty room doesn't run its meters down at all -- while a full "
          "one does, so the measurement works")

    # ---- 3. hungry vs easy, and silence means ordinary ------------------
    E.SPECIES_DATA.setdefault("guzzler", {})["spec"] = {"meter_draw": 3.0}
    E.SPECIES_DATA.setdefault("nibbler", {})["spec"] = {"meter_draw": 0.5}
    E.SPECIES_DATA.setdefault("plain", {})["spec"] = {}          # says nothing
    # Roomy on purpose: a meter can't fall past empty, so a comparison run in
    # a tight room reads 1.0 against 1.5 and says the multiplier is broken when
    # it's only the floor.
    g = drained(room({"guzzler": 4}, slots=24))
    n = drained(room({"nibbler": 4}, slots=24))
    p = drained(room({"plain": 4}, slots=24))
    check(g > p > n, "a hungry species uses more, an easy one less",
          "guzzler %.3f, plain %.3f, nibbler %.3f" % (g, p, n))
    check(abs(p - drained(room({"cat": 4}, slots=24))) < 1e-9,
          "a species that says nothing is an ordinary appetite")
    check(abs(g - p * 3) < 0.01, "and the number means what it says (3x)",
          "%.4f vs %.4f" % (g, p * 3))

    # ---- 4. per-meter draw ---------------------------------------------
    # A shoal clouds the WATER without eating more hay.
    E.SPECIES_DATA.setdefault("shoal", {})["spec"] = {
        "meter_draw": {"water": 4.0, "default": 1.0}}
    r = room({"shoal": 4}, slots=24, meters=("food", "water"))
    st = {"rooms": [r], "village": [], "den": [], "expecting": [],
          "last_tick": E.time.time() - HOUR}
    E.apply_elapsed_time(st)
    food_left = st["rooms"][0]["meters"]["food"]
    water_left = st["rooms"][0]["meters"]["water"]
    check(water_left < food_left,
          "a shoal clouds the water faster than it eats",
          "water %.3f, food %.3f" % (water_left, food_left))
    check(abs((1 - food_left) - p) < 0.01,
          "...and its food is an ordinary appetite",
          "%.4f vs %.4f" % (1 - food_left, p))

    # ---- 5. the heartbeat agrees with the catch-up ----------------------
    # Two copies of this loop exist. A park whose meters mean one thing while
    # you play and another while you're away is worse than either rule.
    a = room({"guzzler": 3, "nibbler": 2}, slots=10, meters=("food", "water"))
    b = room({"guzzler": 3, "nibbler": 2}, slots=10, meters=("food", "water"))
    st_a = {"rooms": [a], "village": [], "den": [], "expecting": [],
            "last_tick": E.time.time() - HOUR}
    E.apply_elapsed_time(st_a)
    st_b = {"rooms": [b], "village": [], "den": [], "expecting": [],
            "last_tick": E.time.time() - HOUR, "auto_breeding": False}
    S.tick_world(st_b, E.time.time(), 1.0)
    for m in ("food", "water"):
        check(abs(a["meters"][m] - b["meters"][m]) < 0.01,
              "the heartbeat drains '%s' the same as the catch-up does" % m,
              "%.4f vs %.4f" % (a["meters"][m], b["meters"][m]))

    print()
    if _failures:
        print("FAILED (%d): %s" % (len(_failures), ", ".join(_failures)))
        return 1
    print("meter_draw_smoke: all good.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
