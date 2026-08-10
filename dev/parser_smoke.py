"""Unit smoke for tff_parse -- the scoped parser core (P4), tested in isolation.

tff_parse is not wired into the game yet; this proves the core reads a line into
the right shape and resolves an object with the name > kind > group precedence
(the same rule that fixed the front yard) before any cutover depends on it.

Run from the project root:   python dev/parser_smoke.py     Exit 0 = clean.
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Never touch the real player's user_data -- see dev/_sandbox.py.
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_parse as P  # noqa: E402
import tff_vocab as V  # noqa: E402

_failures = []


def check(ok, label, got=""):
    print(("  ok   " if ok else "  FAIL ") + label
          + (f"   (got: {got!r})" if not ok and got != "" else ""))
    if not ok:
        _failures.append(label)


def main():
    print("Reading a line into the right shape:")

    r = P.parse("dig 3")
    check(r["verb"] == "dig", "'dig 3' -> verb dig", r["verb"])
    check(r["objects"] and r["objects"][0]["quantifier"] == 3,
          "'dig 3' -> quantifier 3")

    r = P.parse("adopt two cats")
    check(r["verb"] == "adopt" and r["objects"][0]["quantifier"] == 2
          and r["objects"][0]["head"] == "cats",
          "'adopt two cats' -> adopt, count 2, head 'cats'",
          r["objects"])

    r = P.parse("go to the front yard")
    check(r["verb"] == "go" and r["separator"] is None
          and len(r["objects"]) == 1 and r["objects"][0]["head"] == "front yard",
          "'go to the front yard' -> go, one object 'front yard' (to/the peeled)",
          r["objects"])

    r = P.parse("care for the cats")
    check(r["verb"] == "care" and r["objects"][0]["head"] == "cats",
          "'care for the cats' -> care, head 'cats'", r["objects"])

    r = P.parse("move Mittens to Indoor 1")
    check(r["verb"] == "move" and r["separator"] == "to"
          and len(r["objects"]) == 2
          and r["objects"][0]["head"] == "Mittens"
          and r["objects"][1]["head"] == "Indoor 1",
          "'move Mittens to Indoor 1' -> two objects, name case kept",
          r["objects"])

    r = P.parse("convert the pond into a glade")
    check(r["verb"] == "convert" and r["separator"] == "into"
          and r["objects"][0]["head"] == "pond"
          and r["objects"][1]["head"] == "glade",
          "'convert the pond into a glade' -> pond / glade (articles peeled)",
          r["objects"])

    r = P.parse("rename Otiscuit to Pebble")
    check(r["verb"] == "rename" and r["objects"][0]["head"] == "Otiscuit"
          and r["objects"][1]["head"] == "Pebble",
          "'rename Otiscuit to Pebble' -> Otiscuit / Pebble")

    r = P.parse("look")
    check(r["verb"] == "look" and r["objects"] == [],
          "'look' -> look, no objects")

    r = P.parse("floomp the widget")
    check(r["verb"] is None and r["rest"] == "floomp the widget"
          and "widget" in r["objects"][0]["head"],
          "unknown verb -> verb None, whole line kept as the object", r)

    print("\nClassifying words against the vocabulary:")
    check("verb" in P.classify("dig"), "'dig' is a verb word")
    check("number" in P.classify("3") and "number" in P.classify("two"),
          "'3' and 'two' are numbers")
    check("separator" in P.classify("to"), "'to' is an object separator")
    check("kind" in P.classify("yard", kind_map=V.KIND_WORDS),
          "'yard' is a kind word (given the kind map)")

    print("\nResolving an object -- name beats a type word inside it:")
    scope = {
        "rooms": [
            {"name": "the front yard", "type": "outdoor", "id": "fy"},
            {"name": "Outdoor 2", "type": "outdoor", "id": "o2"},
            {"name": "Indoor 1", "type": "indoor", "id": "i1"},
        ],
        "creatures": ["Mittens", "Otis"],
        "places": {"village": "village", "den": "den", "park": "park",
                   "sanctuary": "village"},
        "kind_words": V.KIND_WORDS,
    }

    def ref(text):
        return P.resolve_reference({"head": text}, scope)

    kind, val = ref("the front yard")
    check(kind == "room" and val["id"] == "fy",
          "'the front yard' -> that room (name wins over 'yard')", (kind, val))
    kind, val = ref("front yard")
    check(kind == "room" and val["id"] == "fy",
          "'front yard' (no 'the') -> that room (article-agnostic)")
    kind, val = ref("yard")
    check(kind == "room_type" and val == "outdoor",
          "bare 'yard' -> the outdoor room TYPE", (kind, val))
    kind, val = ref("outdoor")
    check(kind == "room_type" and val == "outdoor",
          "bare 'outdoor' -> the outdoor room type")
    kind, val = ref("Mittens")
    check(kind == "creature" and val == "Mittens", "'Mittens' -> the creature")
    kind, val = ref("sanctuary")
    check(kind == "place" and val == "village",
          "'sanctuary' -> the village (place synonym)")
    kind, val = ref("nowhere in particular")
    check(kind == "none", "an unknown phrase -> none (caller can did-you-mean)")

    # Two rooms whose names share a key -> flagged ambiguous, not guessed.
    amb_scope = {"rooms": [{"name": "the pond", "type": "aquatic", "id": "p1"},
                           {"name": "pond", "type": "aquatic", "id": "p2"}],
                 "creatures": [], "places": {}, "kind_words": V.KIND_WORDS}
    kind, val = P.resolve_reference({"head": "pond"}, amb_scope)
    check(kind == "ambiguous" and len(val) == 2,
          "two rooms sharing a name-key -> ambiguous (ask which)", (kind, val))

    print("\n" + "=" * 56)
    if _failures:
        print(f"FAILED: {len(_failures)} check(s):")
        for f in _failures:
            print("  - " + f)
        return 1
    print("ALL PASS -- the parser core reads shape and resolves by precedence.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
