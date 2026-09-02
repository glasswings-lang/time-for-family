"""disagreement_log - find the words the verbs disagree about, by measuring.

NOT a smoke test. The instrument that answers the question the keeper asked:

    "the stuff I fumbled on weren't *stuck* in the git's convention? they went
     through but clearly weren't the result I meant"

They are right, and it is worse than it sounds. tff_playlog's `stuck` flag is
fifteen phrases matched against the REPLY -- "I couldn't find", "did you mean",
"there's no room". It marks turns that SOUNDED like refusal. A command that
cheerfully does the wrong thing produces a warm, fluent, entirely wrong reply
and is logged `stuck: false`, a clean successful turn. `look cats here`
describes the whole room and drops "cats" in silence. `check on everyone`
answered with a single baby glimmer. Both logged as fine.

So the silent ones cannot be found by reading the log. Text heuristics do not
rescue it either: in this game typing the same thing twice is usually affection
(`dig 100` x272, `pet` x259), not friction, so "they retyped it" separates
nothing.

But the disagreement itself is directly measurable, and that is what this does.

HOW
---
Take every distinct phrase the player ever typed after a verb. Hand each phrase
to every resolver on its own and ask: do you claim this? A phrase claimed by two
or more resolvers is a phrase the verbs MUST answer differently, because they
ask in different orders (see dev/raw_phrase_smoke.py for the six orders). That
is not a guess about intent. It is a proof that two verbs give two answers.

    python dev/disagreement_log.py

The count it prints is the third number worth watching, alongside the ratchet:

    verbs still guessing (dev/raw_phrase_smoke.py)   41 -> 0
    phrases verbs disagree about (this)               ? -> 0
    replies changed by a step  (dev/replay_log.py)   reviewed one by one

At zero, no phrase can mean two things depending on which verb you said it to.
"""

import argparse
import collections
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))

import replay_log  # noqa: E402  (freeze / point_engine_at / load_log)

# Each resolver, with a plain-English name for what it claims a phrase to BE.
# (Signature differences are handled in _claims.)
WHAT = [
    ("room",     "a room"),
    ("place",    "the village / den / park"),
    ("creature", "one creature"),
    ("collective", "a group of creatures"),
    ("species",  "a kind of animal"),
    ("room_type", "a kind of room"),
]


def _claims(play, state, phrase):
    """Which resolvers claim `phrase`? Returns a set of the WHAT keys.

    Every call is wrapped: a resolver that raises _DidYouMean / _Ambiguous is
    still CLAIMING the phrase (it recognised it and wants a choice), which is
    exactly the disagreement we are measuring, so those count as a claim.
    """
    got = set()

    def try_(key, fn):
        try:
            r = fn()
        except (play._DidYouMean, play._Ambiguous):
            got.add(key)          # recognised it, wants disambiguation
            return
        except Exception:
            return
        # CAREFUL: _resolve_place and _resolve_creature return a PAIR, and they
        # return (None, None) on a miss -- which is truthy in Python, because a
        # two-item tuple is a non-empty container. A plain `if r:` therefore
        # scored every miss as a hit and reported 372 of 372 phrases ambiguous.
        # A tuple counts only if something in it is actually there.
        if isinstance(r, tuple):
            if any(x is not None for x in r):
                got.add(key)
        elif r:
            got.add(key)

    try_("room", lambda: play._resolve_room(state, phrase))
    try_("place", lambda: play._resolve_place(state, phrase))
    try_("creature", lambda: play._resolve_creature(state, phrase))
    try_("collective", lambda: play._resolve_collective(state, phrase))
    try_("species", lambda: play._resolve_species(phrase))
    try_("room_type", lambda: play._resolve_room_type(phrase))
    return got


def phrases_from_log(rows, play):
    """Every distinct object phrase typed after a verb, lowercased-unique."""
    import tff_vocab
    vmap = tff_vocab.verb_word_map()
    import tff_parse
    seen = {}
    for r in rows:
        cmd = (r.get("cmd") or "").strip()
        if not cmd:
            continue
        try:
            p = tff_parse.parse(cmd, verb_map=vmap)
        except Exception:
            continue
        for ob in p.get("objects") or []:
            for form in (ob.get("head"), ob.get("raw")):
                form = (form or "").strip()
                if form and len(form) < 60:
                    seen.setdefault(form.lower(), form)
    return list(seen.values())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--park", default=str(replay_log.DEFAULT_PARK))
    ap.add_argument("--show", type=int, default=30)
    ap.add_argument("--out", default=None)
    ap.add_argument("--snapshot",
                    default=str(ROOT / "dev" / "baselines" / "snapshot"),
                    help="the same durable park copy the replay uses, so all "
                         "three instruments measure one world")
    args = ap.parse_args()

    rows = replay_log.load_log(args.park)
    save, ud = replay_log.freeze(args.park, snap_dir=args.snapshot)
    replay_log.point_engine_at(ud)
    import tff_play as play

    state = play._load(str(save))
    words = phrases_from_log(rows, play)
    print(f"distinct phrases typed after a verb: {len(words)}")

    amb = []
    for w in words:
        got = _claims(play, state, w)
        if len(got) >= 2:
            amb.append((w, sorted(got)))

    print(f"phrases MORE THAN ONE resolver claims: {len(amb)}")
    print("  (each of these means something different depending on which verb "
          "you say it to)")

    by_pair = collections.Counter(" + ".join(g) for _, g in amb)
    print("\n-- which meanings collide, most common first --")
    for pair, n in by_pair.most_common(12):
        print(f"  {n:4d}  {pair}")

    print(f"\n-- {min(args.show, len(amb))} examples --")
    for w, g in amb[:args.show]:
        print(f"  {w!r:34s} could be: {', '.join(g)}")

    if args.out:
        pathlib.Path(args.out).write_text(
            json.dumps({"count": len(amb), "phrases": len(words),
                        "ambiguous": amb}, ensure_ascii=False, indent=1),
            encoding="utf-8")
        print(f"\nwrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
