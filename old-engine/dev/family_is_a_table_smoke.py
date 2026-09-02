"""Who someone can BE to someone else is a table, not an if-chain.

Item 3 of the order of work in docs/design/what-survives-without-a-model.md,
and the one it calls "most of what 'what is family-shaped about this game' was
asking for". A park could always rename `sibling`; it could never HAVE a
grandparent, because the set of relations was six `if`s in `_relation_tier`
with its words hand-written in four more places in tff_play_core. Adding one
meant editing five spots in Python -- which is exactly the line that document
is about: the words are the keeper's, the set was not.

What is pinned here:

**The six that existed still resolve exactly as they did**, in the same order
-- your partner is your partner even if they are also somehow family. This is
a migration, so preserving behaviour is half the test, and these checks pass on
the old code on purpose.

**A new relation is ONE ROW.** The real proof, and the one that fails on the
old code: append a row to FAMILY_TIERS and a creature must resolve to it, get
its two label slots wired up, and PRINT as something sensible -- without
touching `_relation_tier`, `_LABEL_LINE_KEYS`, `_DEFAULT_LABELS` or the
describing.txt seed. If any of those still needed a hand, the table is
decoration.

**A row with no shipped word still prints.** A new tier falls back to its own
key rather than raising KeyError on the line that lists who is in the room with
you. A relation you can add but that crashes the room listing is not a relation
you can add.

**And the constraint that shapes the whole design: every test is a field
compare between two creatures already in hand.** A room in the real park holds
8,210 creatures and `_company_summary` asks this question once per companion,
so a relation that had to go LOOKING -- walking a family tree for a
grandparent -- would be quadratic in that room. That is the bonding-clock
mistake (a timer per couple in a room of 837 gave 171,976 of them and a 10.3 MB
save). Checked by counting, not by timing: resolving across a crowd must not
read anything but the two creatures being compared.

Run from project root:   python dev/family_is_a_table_smoke.py
Exit 0 = clean.
"""

import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_play  # noqa: E402
import tff_play_core as C  # noqa: E402

_failures = []


def check(ok, label, sample=""):
    if ok:
        print("  PASS  " + label)
    else:
        print("  FAIL  " + label + (f"  (got: {sample!r})" if sample else ""))
        _failures.append(label)


def main():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="family-"))
    C.set_vocab_dir(tmp)

    def who(**kw):
        base = {"id": kw.pop("id", "x"), "name": kw.pop("name", "Someone")}
        base.update(kw)
        return base

    print("\nthe six that existed still resolve the same")
    # A couple, their child, that child's sibling, a friend, and a stranger.
    mum = who(id="mum", name="Mum", pair_id="P1")
    dad = who(id="dad", name="Dad", pair_id="P1")
    kid = who(id="kid", name="Kid", pair_id="P2", parent_pair_id="P1")
    sib = who(id="sib", name="Sib", parent_pair_id="P1")
    mate = who(id="mate", name="Mate", pair_id="P2")
    pal = who(id="pal", name="Pal")
    kid["friends"] = ["pal"]
    pal["friends"] = ["kid"]
    stranger = who(id="str", name="Stranger")

    cases = [
        (kid, mate, "partner"),
        (kid, pal, "friend"),
        (kid, mum, "parent"),
        (mum, kid, "child"),
        (kid, sib, "sibling"),
        (kid, stranger, "close to"),
    ]
    for a, b, expected in cases:
        got = tff_play._relation_tier(a, b)
        check(got == expected,
              f"{b['name']} is {a['name']}'s {expected}", got)

    # Order is the rule, not an accident: someone who is BOTH your partner and
    # (somehow) your sibling reads as your partner. Paired with the plain
    # sibling case above, so this can't pass by everything returning 'partner'.
    both = who(id="both", name="Both", pair_id="P2", parent_pair_id="P1")
    check(tff_play._relation_tier(kid, both) == "partner"
          and tff_play._relation_tier(kid, sib) == "sibling",
          "partner beats sibling when someone is both, while a plain sibling "
          "still reads as a sibling -- the ORDER of the table is the rule",
          tff_play._relation_tier(kid, both))

    print("\na relation nobody shipped is one row")
    # On code where the table does not exist yet, SAY so and keep going rather
    # than dying on the attribute -- the same reason petting_is_a_need_smoke
    # stands in a placeholder. Watching a smoke fail on purpose is worth more
    # when it reports the whole shape of what is missing instead of stopping at
    # the first piece.
    original = getattr(C, "FAMILY_TIERS", None)
    if original is None:
        for lbl in ("a grandparent resolves from a new row",
                    "its describing.txt line keys wire themselves up",
                    "a row with no shipped word still prints",
                    "the park can say what Gran is to Kid2"):
            check(False, lbl + " -- FAMILY_TIERS does not exist; relations are "
                               "still an if-chain")
        print()
        print("FAILED %d check(s):" % len(_failures))
        for f in _failures:
            print("  - " + f)
        return 1
    try:
        # Grandparent, exactly as it would really be written: a field compare
        # between two creatures in hand, no tree-walking.
        C.FAMILY_TIERS = original[:-1] + (
            ("grandparent", "grandparents", "couple",
             "call a grandparent", "call two or more grandparents"),
        ) + original[-1:]

        gran = who(id="gran", name="Gran", pair_id="P0")
        kid2 = who(id="kid2", name="Kid2", parent_pair_id="P1",
                   grandparent_pair_ids=["P0"])

        # Paired with the stranger, so "it said grandparent" can't be a
        # function that returns the last thing it looked at.
        check(tff_play._relation_tier(kid2, gran) == "grandparent"
              and tff_play._relation_tier(kid2, stranger) == "close to",
              "a grandparent resolves from the new row, and a stranger still "
              "falls through to the catch-all -- so the row fired for the "
              "right creature, not for everyone",
              tff_play._relation_tier(kid2, gran))

        _lk = C.label_line_keys()
        check(_lk.get("call a grandparent") == ("kin", "grandparent")
              and _lk.get("call two or more grandparents")
              == ("kin_many", "grandparent")
              and _lk.get("call a partner") == ("kin", "partner"),
              "both its describing.txt line keys wired themselves up, singular "
              "and plural, with nothing hand-written -- and the shipped rows "
              "are still there beside it, so this is not a map that got "
              "replaced wholesale",
              _lk.get("call a grandparent"))

        labels = C.describing_labels()
        check(labels.get(("kin", "grandparent")) == "grandparent"
              and labels.get(("kin_many", "grandparent")) == "grandparents"
              and labels.get(("kin", "partner")),
              "and it PRINTS -- a row with no shipped word falls back to its "
              "own key instead of raising on the line that lists who is here, "
              "while the shipped words are untouched",
              labels.get(("kin", "grandparent")))

        # The whole point, said as the player would meet it.
        check(tff_play._relation_to(kid2, gran) == "grandparent",
              "so the park can say what Gran is to Kid2, which it could not "
              "do at all before this table existed",
              tff_play._relation_to(kid2, gran))
    finally:
        C.FAMILY_TIERS = original

    check(C.family_tier_keys() == ("partner", "friend", "parent", "child",
                                   "sibling", "close to"),
          "and the table is back to the shipped six afterwards (control)",
          C.family_tier_keys())

    print("\nit stays a field compare, however big the room")
    # Count reads. Resolving a relation must touch ONLY the two creatures
    # being compared -- never go looking through the room. Counting, not
    # timing: the bonding lesson (171,976 timers) was found by counting.
    reads = {"n": 0}

    class Watched(dict):
        def get(self, k, d=None):
            reads["n"] += 1
            return dict.get(self, k, d)

    crowd = [Watched(who(id=f"c{i}", name=f"C{i}", parent_pair_id="P1"))
             for i in range(200)]
    me = Watched(who(id="me", name="Me", parent_pair_id="P1"))
    reads["n"] = 0
    for other in crowd:
        tff_play._relation_tier(me, other)
    per_pair = reads["n"] / len(crowd)
    check(per_pair < 12 and reads["n"] > 0,
          f"resolving against 200 companions reads a small fixed number of "
          f"fields per pair ({per_pair:.1f}), not a sweep of the crowd -- and "
          f"it read something, so the counter is live",
          f"{reads['n']} reads over {len(crowd)} pairs")

    print("\nand the table is a file you can open")
    tff_play.command(str(tmp / "park.json"), "look")   # seeds the word files
    fam = tmp / "family.txt"
    shipped = fam.read_text(encoding="utf-8") if fam.exists() else ""
    check("this one: parents" in shipped and "Parent" in shipped
          and "grandparents   the couples that had their parents" in shipped,
          "family.txt is seeded into park_words -- written OUT of the table, "
          "so file and code cannot disagree, and it LISTS the words you may "
          "use, so nobody has to guess what is allowed")

    check("Cousin" in shipped and "this one: grandparents" in shipped,
          "and it carries a worked example of a relation the park does NOT "
          "ship, so the way to invent one is on the page rather than in "
          "somebody's head")

    def rewrite(extra):
        fam.write_text(shipped.replace("\n\nClose to", extra + "\n\n\nClose to"),
                       encoding="utf-8")

    rewrite("\n\nGrandparent\nthis one: grandparents\nthe other: couple")
    gp = who(id="gp", name="Gran", pair_id="P0")
    sprout = who(id="gk", name="Sprout", parent_pair_id="P1",
                 grandparent_pair_ids=["P0"])
    check("grandparent" in C.family_tier_keys()
          and tff_play._relation_tier(sprout, gp) == "grandparent"
          and tff_play._relation_tier(sprout, stranger) == "close to",
          "four lines added to family.txt give the park a grandparent on the "
          "NEXT turn with no restart -- and a stranger still falls through, so "
          "the row matched the right animal and not everyone",
          C.family_tier_keys())

    # The one that proves the engine stopped deciding what a relation IS.
    # Cousin is not a shipped row, has no code anywhere, and is written here
    # exactly as the file's own example says to write it.
    rewrite("\n\nCousin\nthis one: grandparents\nthe other: grandparents")
    one = who(id="c1", parent_pair_id="PA", grandparent_pair_ids=["G1", "G2"])
    two = who(id="c2", parent_pair_id="PB", grandparent_pair_ids=["G1", "G9"])
    check(tff_play._relation_tier(one, two) == "cousin"
          and tff_play._relation_tier(kid, sib) == "sibling"
          and tff_play._relation_tier(one, stranger) == "close to",
          "COUSIN -- a relation with no code behind it anywhere -- works from "
          "the file alone, while real siblings still read as siblings and an "
          "unrelated animal still falls through",
          C.family_tier_keys())

    # Strict where being wrong would quietly rewrite whose family is whose.
    rewrite("\n\nVibes\nthis one: vibes\nthe other: vibes")
    check("vibes" not in C.family_tier_keys()
          and "partner" in C.family_tier_keys(),
          "a word the park cannot actually take off a creature DROPS that "
          "entry rather than guessing, while the rest of the file still "
          "loads -- one bad line does not cost you the others",
          C.family_tier_keys())

    # An unreadable file must never leave a park unable to say who anyone is.
    fam.write_text("# nothing but a comment\n", encoding="utf-8")
    check(C.family_tier_keys() == ("partner", "friend", "parent", "child",
                                   "sibling", "close to")
          and tff_play._relation_tier(kid, mate) == "partner",
          "a file with nothing in it falls back to the shipped six and the "
          "park goes on answering -- proved by resolving one, so this is not "
          "an empty list read back as a match",
          C.family_tier_keys())

    print("\na baby is born knowing who its grandparents are")
    # The ids those rows read have to be STAMPED at birth, or every one of
    # them is a rule about something nothing carries.
    src = (ROOT / "tff_engine.py").read_text(encoding="utf-8")
    check("grandparent_pair_ids" in src and '"parent_pair_id": pair_id' in src,
          "births stamp grandparent_pair_ids alongside parent_pair_id, so a "
          "grandparent or a cousin stays a set overlap and is never a walk "
          "back up the family tree")

    print()
    if _failures:
        print("FAILED %d check(s):" % len(_failures))
        for f in _failures:
            print("  - " + f)
        return 1
    print("All family-table checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
