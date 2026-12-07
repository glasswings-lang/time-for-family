"""small_words_smoke - the last of the little word lists that had no file.

Covers five that were each a one-off frozenset somewhere:

  * leaving.txt  -- how you say you're done. There were TWO hardcoded lists
    that disagreed: the console took 'bye', the terminal took 'q'. Which word
    closed the game depended on how you'd opened it.
  * time_words.txt -- sec / min / hour / day, what you type for "how long".
  * picking.txt  -- 'the first one' / 'that one', for choosing from a
    did-you-mean. Counts from 1 in the file, because people do.
  * the nickname verbs (remember / call / nickname) as REAL verb tokens in
    actions.txt. This one is a bug fix as much as a surfacing -- see below.
  * 'nursery' for the den, which turned out to already be in places.txt; the
    code just wasn't reading it.

THE BUG WORTH KEEPING: 'remember' was not a verb the game knew, so it fell
through to the learned-alias map -- and a real park had 'remember' taught as
'help'. The one command whose reply says "say: remember <room> as <name>"
answered that exact phrasing by dumping the entire help text. A word the game
names in its own instructions has to be a word it knows.

Verified to FAIL on the pre-change code.

Run from project root:   python dev/small_words_smoke.py
Sandboxed. Exit 0 = clean.
"""

import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_engine as E  # noqa: E402
import tff_play as t  # noqa: E402
import tff_play_core
import tff_vocab as V  # noqa: E402

_failures = []


def check(cond, label, sample=""):
    if cond:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label}" + (f"  (got: {sample!r})" if sample else ""))
        _failures.append(label)


def main():
    E.load_types()
    E.load_text_assets()
    E.load_announcements(E.TEXT_DIR)
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_small_"))
    save = str(tmp / "p.json")
    t.command(save, "look")                # seeds every word file

    vd = pathlib.Path(t.vocab_path())

    def add(name, line):
        f = vd / name
        f.write_text(f.read_text(encoding="utf-8") + "\n" + line + "\n",
                     encoding="utf-8")

    # -- 1. leaving words, one file for both ways in ---------------------------
    print("\nhow you say you're done")
    check((vd / "leaving.txt").exists(), "leaving.txt seeded")
    lw = V.leaving_words(vd)
    check({"quit", "exit", "q", "bye"} <= lw,
          "every word BOTH old lists had now works", sorted(lw))
    add("leaving.txt", "ciao")
    check("ciao" in V.leaving_words(vd), "a word you add works")
    add("leaving.txt", "q = off")
    check("ciao" in V.leaving_words(vd) and "q" not in V.leaving_words(vd),
          "'q = off' turns one off")

    # -- 2. time words ---------------------------------------------------------
    print("\nhow long something takes")
    for text, secs in (("1 hour", 3600), ("30 min", 1800), ("1h 30m", 5400),
                       ("an hour", 3600), ("2 days", 172800), ("60", 60)):
        check(E.parse_duration(text) == secs, f"{text!r} = {secs}s",
              E.parse_duration(text))
    # 'heure = hour' in time_words.txt used to be checked here. Time words are
    # back in the code since 7 Dec 2026 (the keeper's call); the shipped ones
    # are what's checked above.
    try:
        E.parse_duration("two hours")
        check(False, "a word-number still gets the friendly nudge")
    except ValueError as e:
        check("digit" in str(e), "a word-number still gets the friendly nudge",
              str(e))

    # -- 3. picking words, 1-based in the file --------------------------------
    print("\npicking one of the offered guesses")
    pw = V.picking_words(vd)
    check(pw.get("first") == 0 and pw.get("second") == 1,
          "the file counts from 1, the code gets 0-based", dict(list(pw.items())[:3]))
    add("picking.txt", "le premier = 1")
    check(V.picking_words(vd).get("le premier") == 0
          and V.picking_words(vd).get("second") == 1,
          "a phrase you add works, and the shipped ones still do")
    add("picking.txt", "top one = off")
    check("le premier" in V.picking_words(vd)
          and "top one" not in V.picking_words(vd),
          "'top one = off' turns one off")

    # -- 4. the nickname verbs are real verbs ---------------------------------
    print("\nthe room-nickname words")
    actions = (vd / "actions.txt").read_text(encoding="utf-8")
    check("remember = nickname" in actions and "call = nickname" in actions,
          "seeded into actions.txt as real lines")
    check(V.verb_word_map().get("remember") == "nickname",
          "'remember' is a verb the game knows")
    # The bug: with 'remember' unknown, a learned alias could hijack it.
    tff_play_core._ALIASES_PATH_OVERRIDE = str(tmp / "aliases.json")
    (tmp / "aliases.json").write_text('{"verbs": {"remember": "help"}}',
                                      encoding="utf-8")
    # Give it a room to name, so the check can watch the word DO its job
    # rather than explain itself. Until 2026-08-21 a solo park printed the
    # syntax and stopped -- the nickname layer lived in the server -- and this
    # check proved the alias hadn't hijacked the word by matching that
    # explanation. The invariant is the same; the evidence for it moved.
    E.STATE_FILE = pathlib.Path(save)
    _st = E.load_state()
    _st.setdefault("rooms", []).append(
        {"id": "sw1", "name": "Indoor 1", "type": "indoor", "slots": 4,
         "creatures": [], "meters": {}})
    E.save_state(_st)
    reply = t.command(save, "remember Indoor 1 as the cottage")
    check("the cottage" in reply and "Indoor 1" in reply,
          "'remember' names the room -- so a 'remember: help' alias did not "
          "hijack it", reply[:90])
    check("the cottage" in reply
          and "Type a command in plain words" not in reply,
          "...and the reply is not the help text the alias points at",
          reply[:70])
    check("- describe" not in reply and "look  " not in reply,
          "and it does not dump the whole help text", reply[:70])
    tff_play_core._ALIASES_PATH_OVERRIDE = None

    # -- 5. 'nursery' comes from places.txt -----------------------------------
    print("\n'nursery' for the den")
    check("nursery = den" in (vd / "places.txt").read_text(encoding="utf-8"),
          "places.txt already had it")
    r = t.command(save, "expand the nursery")
    check("den" in r.lower(), "and the code reads it now", r[:60])
    add("places.txt", "the nest = den")
    check("den" in t.command(save, "expand the nest").lower(),
          "a place word you add works too",
          t.command(save, "expand the nest")[:60])

    print()
    if _failures:
        print(f"FAILED: {len(_failures)} check(s)")
        sys.exit(1)
    print("ALL PASS -- the small word lists belong to the player.")


if __name__ == "__main__":
    main()
