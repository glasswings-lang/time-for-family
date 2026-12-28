"""needs_word_smoke -- you can ASK what wants looking after.

Needs shipped 2026-08-19 and work: they run down, they get spoken when they go
low, `look <creature>` prints them. But `needs` was not a word the park knew,
so the word a person reaches for FIRST dead-ended on "I don't know the word
'needs' yet". Found in the keeper's play log, 2026-08-20, as the very last line
they typed. A feature you cannot ask for by name is one you have to already
know about.

Two shapes, and the difference between them is the point:

  * `needs <creature>` / `needs <animal>` -- in full. The single-creature view
    already carries every need, and this reuses it rather than rendering a
    second time.
  * bare `needs` -- only what is RUNNING LOW where you're standing. Not
    everything: a room listing carrying every need for every animal is exactly
    the wall the roll-call caps exist to prevent, and tff_engine shows the full
    set on the single-creature view for that reason.

Run from project root:   python dev/needs_word_smoke.py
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
    save = _sandbox.save_path("needs_word.json")
    P.command(save, "look")
    for _ in range(40):
        b = P.command(save, "build an indoor room called the parlour")
        if "built" in b.lower():
            break
        P.command(save, "dig 400")
    P.command(save, "adopt cat")
    P.command(save, "go to the parlour")
    E.STATE_FILE = pathlib.Path(save)
    names = [c["name"] for c in E.load_state()["rooms"][0]["creatures"]]

    print("\nthe word itself")
    r = P.command(save, "needs")
    check("don't know the word" not in r.lower() and len(r.strip()) > 0,
          "'needs' is a word the park knows", r[:120])

    print("\nasking about a KIND of animal")
    r = P.command(save, "needs cats")
    check("cats" in r.lower() and "don't know the word" not in r.lower()
          and len(r) > 20,
          "'needs cats' answers about cats", r[:140])
    r = P.command(save, "needs fish")
    # fish ship with an empty needs.txt on purpose -- a restful animal is a
    # design choice, and the reply has to be a real answer, not a shrug.
    check("fish" in r.lower() and "don't know the word" not in r.lower(),
          "a species that needs nothing says so, rather than saying nothing",
          r[:140])

    print("\nasking about ONE animal -- and the needs actually appear")
    r = P.command(save, "needs %s" % names[0])
    check(names[0] in r and ":" in r,
          "'needs <creature>' names them and carries their needs", r[:160])

    print("\nbare 'needs' answers about where you are standing")
    r = P.command(save, "needs")
    check("parlour" in r.lower(), "it names the room you're in", r[:140])

    print("\n...and a need that is actually low SHOWS UP there")
    st = E.load_state()
    needs = E.species_needs("cat")
    drain = [n for n in needs if n.get("decay_seconds")]
    if drain:
        key = drain[0]["key"]
        for c in st["rooms"][0]["creatures"]:
            c["needs"] = {key: 0.0}
        E.save_state(st)
        r = P.command(save, "needs")
        check(names[0] in r or names[1] in r,
              "an animal with an empty need is named by bare 'needs'", r[:180])
    else:
        print("  ..   cat has no draining need to empty; skipped")

    print("\nand it says what to TYPE, and typing it works, for every animal")
    # 22 Dec 2026, the keeper: "How do you meet needs, again? the help doesn't
    # cover it". Nothing did; and where two needs shared a word, only the first
    # could ever be met.
    (E.TEXT_DIR / "species" / "mouse").mkdir(parents=True, exist_ok=True)
    (E.TEXT_DIR / "species" / "mouse" / "needs.txt").write_text(
        "Crumbs\nyou say: twitch at\nruns out after: 2 hours\n\n\n"
        "Trust\nyou say: twitch at\nruns out after: never\n", encoding="utf-8")
    declared = E.data_declared_verbs()
    tried = 0
    for sid in sorted(E.SPECIES_DATA):
        said = P.command(save, "needs " + sid)
        for need in E.species_needs(sid):
            word = P._need_word(need, declared)
            st = E.load_state()
            c = st["rooms"][0]["creatures"][0]
            st["rooms"][0]["creatures"] = [c]
            c.update(species=sid, affection=0.0,
                     needs={n["key"]: 0.0 for n in E.species_needs(sid)})
            E.save_state(st)
            told = P.command(save, "needs " + c["name"])
            P.command(save, "%s %s" % (word, c["name"]))
            now = E.creature_need_value(
                E.load_state()["rooms"][0]["creatures"][0], need)
            tried += 1
            if not (now > 0 and "  %s: " % word in said
                    and "  %s %s: " % (word, c["name"]) in told):
                check(False, "%s: '%s' looks after %s, and it says so"
                      % (sid, word, need["key"]), (now, said, told))
    check(tried > 30, "every need of every animal can be met (%d)" % tried)
    st = E.load_state()
    c = st["rooms"][0]["creatures"][0]
    c.update(species="mouse", needs={"crumbs": 0.0})
    E.save_state(st)
    r = P.command(save, "needs")
    check("twitch at: %s is out of crumbs" % c["name"] in r,
          "bare 'needs' says it as a sentence, with what to type", r)
    r = P.command(save, "help caring")
    check("twitch at %s: " % c["name"] in r and "their crumbs" in r,
          "help shows one with that animal's own word", r)

    print("\nout in the park it points you somewhere, never dead-ends")
    P.command(save, "go to the park")
    r = P.command(save, "needs")
    check("go to" in r.lower() and "don't know the word" not in r.lower(),
          "'needs' with nowhere to answer about says what to do instead",
          r[:150])

    print()
    if _fail:
        print(f"FAILED {len(_fail)} check(s):")
        for f in _fail:
            print("  - " + f)
        return 1
    print("ALL PASS -- what wants looking after is something you can ask.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
