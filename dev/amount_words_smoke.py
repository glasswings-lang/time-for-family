"""amount_words_smoke -- how you say HOW MANY is a word in a file.

`expand the nook by 7` / `to 40`. Those two words were ('by', 'to') inside a
function in tff_play, which is player vocabulary in code -- and invisible to
dev/vocab_surfacing_smoke, which reads lists written at the TOP of a file or in
a class body and never inside a function. The keeper spotted that it belonged in a
file; the guard could not have told them, and still can't.

Also pinned here, because the two words only work together: 'by' is BOTH an
amount word and a paying word (`expand the nook by treasure`), told apart by
what follows. A number means an amount, a thing means payment. Before that,
`expand the nook by 7 by treasure` added exactly ONE slot and said so
cheerfully -- the confident-wrong-answer shape, not a refusal.

Run from project root:   python dev/amount_words_smoke.py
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
import tff_play as P  # noqa: E402

_fail = []


def check(cond, label, sample=""):
    print(("  PASS  " if cond else "  FAIL  ") + label
          + ("" if cond else f"\n          got: {sample!r}"))
    if not cond:
        _fail.append(label)


def main():
    E.load_types(); E.load_text_assets(); E.load_announcements(E.TEXT_DIR)
    save = _sandbox.save_path("amounts.json")
    P.command(save, "look")
    for _ in range(40):
        b = P.command(save, "build an indoor room called the nook")
        if "built" in b.lower():
            break
        P.command(save, "dig 400")
    for _ in range(6):
        P.command(save, "dig 400")

    def slots():
        st = E.load_state()
        for r in st.get("rooms", []):
            if r.get("name") == "the nook":
                return int(r.get("slot_count", 0))
        return -1

    E.STATE_FILE = pathlib.Path(save)

    print("\nthe file exists, and says what it is")
    path = E.TEXT_DIR / "park_words" / "amounts.txt"
    # getattr, not a plain call, so this smoke still RUNS against code that
    # predates the file -- and then fails on the behaviour, which is the
    # evidence worth having. Blowing up on a missing attribute proves only
    # that a function is new. CLAUDE.md rule 1.
    loader = getattr(P, "_load_amount_words", None)
    if loader:
        loader()
    body = path.read_text(encoding="utf-8") if path.exists() else ""
    check(path.exists() and "by = add" in body and "to = total" in body,
          "amounts.txt is seeded with the words the game ships", body[:90])

    print("\nthe amount is the amount, whatever else is in the line")
    for phrase, want in (("expand the nook by 5", 5),
                         ("expand the nook by 4 using treasures", 4),
                         ("expand the nook by 6 by treasure", 6)):
        before = slots()
        r = P.command(save, phrase)
        got = slots() - before
        # Paired on purpose: "it didn't add 1" is equally true of a refusal.
        check(got == want and "added" in r.lower(),
              f"{phrase!r} adds {want}, not something else (added {got})",
              r[:130])

    print("\n'to' still means a total, not an amount to add")
    before = slots()
    P.command(save, "expand the nook to %d" % (before + 3))
    check(slots() == before + 3, "'to N' grows the room until it holds N",
          f"{before} -> {slots()}")

    print("\nyour own word works, which is the point of the file")
    path.write_text(path.read_text(encoding="utf-8") + "\nplus = add\n",
                    encoding="utf-8")
    before = slots()
    r = P.command(save, "expand the nook plus 2")
    check(slots() == before + 2 and "added" in r.lower(),
          "a word added to amounts.txt is understood next turn", r[:130])

    print()
    if _fail:
        print(f"FAILED {len(_fail)} check(s):")
        for f in _fail:
            print("  - " + f)
        return 1
    print("ALL PASS -- how many is a word you can change.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
