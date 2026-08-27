"""raw_phrase_smoke - a RATCHET on verbs that guess at what a word means.

THE NUMBER THIS GUARDS IS 10, AND IT MAY ONLY EVER GO DOWN.
(It was 41 before thirteen verbs were converted. Keep this line and
MAX_GUESSING below in step -- a stale headline here was copied straight
into CLAUDE.md on 2026-08-19 and documented the ratchet as four times
looser than it is.)

What it counts, in plain English: how many places in the game a verb takes the
words you typed as raw text and tries, in its own private order, to work out
what you meant -- is that a room? a group? a creature? a species?

Because each verb picks its own order, verbs disagree about identical words.
That is not a theory; it is measured. Today:

    look     room -> collective -> creature
    list     room -> collective -> creature
    care     meters -> collective -> room -> creature -> species
    breed    collective -> room
    move     collective -> creature,  then place -> room
    rename   room -> creature -> place
    adopt    species -> room

Six different orders across eight verbs. So "care for the cats here" filters to
the cats and "look cats here" describes the whole room and throws 'cats' away --
same words, same park, two answers, and the second one is SILENT. It reads like
a perfectly good reply. It is logged as a successful turn (tff_playlog's `stuck`
flag only catches replies that SOUND like a refusal). That silence is the whole
reason this ratchet exists: the bug cannot be seen from outside the code, so the
count has to be watched from inside it.

The fix is the interactive-fiction shape: ONE scoped resolver with ONE written
precedence -- which already exists, and is already proven on its own by
dev/parser_smoke.py -- called in ONE place, with verbs receiving a resolved
thing instead of raw text. tff_parse.resolve_reference is that resolver. It is
currently called from exactly one of the 65 resolver call sites in the game.

So: each verb converted to the scoped resolver drops this number. At zero, a
verb physically cannot invent its own precedence again, because this test fails
if one tries. That is the guarantee that replaces a human reading the diff.

    python dev/raw_phrase_smoke.py

WHAT IS LEFT, AND WHY IT IS NOT MORE OF THE SAME (handoff, 2026-08-19)
----------------------------------------------------------------------
Thirteen verbs are converted. They DECLARE their blanks in tff_grammar.VERBS
(or SHAPES) and read them through tff_slots, so they never see the raw words.
Converting one is mechanical: put the kinds in the table in the order the verb
used to try them, call `_read_one` / `_read_slots`, use `slots.value(kind)`,
add the verb to CONVERTED, drop the number.

The remaining four are NOT mechanical, and doing them mechanically WILL change
behaviour while looking like a refactor:

  rename (3)  room -> creature -> place
  list_group (3)  room -> collective -> creature
  _start_edit_session (3)  room -> species_in_phrase -> room_type_in_phrase

    These three do not PICK between kinds -- they COMPARE them. `rename`
    resolves a room AND a creature and then applies a rule: a room the player
    NAMED beats a fuzzy creature hit, because creature matching is loose and
    "server room" once matched a creature called Ver. `list_group` falls back
    to the room when the group phrase turns out not to be a group.
    `_start_edit_session` needs to know whether the word is BOTH a critter and
    a room type, so it can ask which you meant instead of guessing.

    tff_slots stops at the first kind that resolves, so it cannot express any
    of that. THE STEP THEY WANT: let a slot keep every kind it tried, not just
    the winner -- Slot.values = {kind: value}, with Slot.kind still the first
    in declared order. Two cautions, and they are the whole design question:
      * resolving every kind means resolving kinds the verb would have
        skipped, and some resolvers RAISE (a did-you-mean, an ambiguity). A
        raise from a kind the old code never reached is a behaviour change.
        Resolve lazily, or catch and record rather than propagate.
      * `Slots.value(kind)` deliberately answers only when that kind WON
        (fixed 2026-08-18 -- it used to hand back whatever won regardless of
        what you asked, which broke `move`). Per-kind storage must not quietly
        undo that.

  give (1)  gift_item

    Its <thing> is your POCKETS, not the park -- `_resolve_gift_item` needs
    your stock. Either the shared lookup learns to read inventory from the
    state it already has, or this one stays and the goal is 1, said out loud
    rather than left looking unfinished.

Lowering MAX_GUESSING by narrowing what gets counted is cheating, and it is the
exact failure mode CLAUDE.md records for vocab_surfacing_smoke ("Don't narrow
the scan to lower the number"). The scan walks the real syntax tree; keep it
that way.
"""

import ast
import collections
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox
import _sources  # noqa: E402  -- one place that knows which files to read  # noqa: E402
_sandbox.install()

# The text layer, in every file it lives in. It was `tff_play.py` alone until
# 2026-08-22, when the authoring walkthroughs were split out into
# tff_play_authoring.py -- and the count immediately "improved" from 10 to 7,
# because three guessing verbs had walked out of the only file being read.
#
# That is the exact move CLAUDE.md forbids for this ratchet: don't narrow the
# scan to lower the number. A split is the sneakiest way to narrow one, because
# nobody edits the smoke and the number falls on its own. Any future split of
# the text layer must add its new file HERE, in the same commit.
# 2026-08-26: it happened AGAIN, exactly as the paragraph above predicted, and
# this time to the person who had just read the paragraph. Six buckets came out
# of tff_play in one day; the count "fell" 10 -> 7 and the ratchet was seconds
# from being lowered to lock in an improvement that had not happened. The three
# verbs had simply walked out of the two files being read. Add every new text
# module here IN THE SAME COMMIT -- and when a split makes this number drop,
# assume the scan lost sight of something until you have proved otherwise.
# Found by GLOB, never by hand. A hand-written list goes stale the day a new
# module appears -- and on 2026-08-26 four smokes in this suite did exactly
# that at once, three of them reporting improvements that had not happened
# because the code they counted had walked into files they did not name.
# `tff_play*.py` catches every bucket, including ones nobody has thought of
# yet. Nothing to remember, nothing to forget.
TARGETS = _sources.text_layer()

# Every function that answers the question "what did they mean by this text?".
# Not just the four obvious ones -- there are thirteen, which is most of why
# the orders drifted apart in the first place.
RESOLVERS = {
    "_resolve_room", "_resolve_creature", "_resolve_collective",
    "_resolve_species", "_resolve_place", "_resolve_room_type",
    "_resolve_species_in_phrase", "_resolve_room_type_in_phrase",
    "_resolve_meter_target", "_resolve_all_rooms_meter",
    "_resolve_group_location", "_resolve_group_filters", "_resolve_gift_item",
}

# The player-facing verbs -- the ones command() dispatches to. A resolver call
# inside one of these is a verb deciding for itself what a word means, which is
# the thing being removed. (Calls inside the resolvers themselves are plumbing;
# they follow for free once the verbs stop calling them directly.)
VERB_HANDLERS = {
    "look", "adopt", "dig", "build", "move", "care", "breed", "give",
    "rename", "expand", "convert", "list_group", "room_accepts", "go_to_room",
    "let_live", "teach", "set_room_area", "_move_group", "_start_edit_session",
}

# Verbs already converted to the scoped resolver. Moving a verb here is the ONLY
# legitimate way to lower MAX_GUESSING. Add it, drop the number by its count.
# 'adopt' was the first, 2026-08-18. It declares its shape in
# tff_grammar.VERBS and reads its blanks through tff_slots, so it never sees
# the raw words and cannot invent an order for them.
CONVERTED = {"adopt", "care", "move", "build", "go_to_room",
             "room_accepts", "convert", "let_live", "teach", "set_room_area",
             "expand", "_move_group", "breed"}

# STAYS AT 10. On 2026-08-26 the six-bucket split made this read 7, and the
# drop was entirely fake -- three guessing verbs had moved into files TARGETS
# did not list. With the scan widened to all ten text modules the count is 10
# again, exactly where it was. Sorting the buckets did not convert a single
# verb here, and a comment claiming it had was written and deleted.
MAX_GUESSING = 10


def _owners(tree):
    """line number -> innermost enclosing def name."""
    own = {}

    def walk(node, stack):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                stack2 = stack + [child.name]
                for ln in range(child.lineno, (child.end_lineno or child.lineno) + 1):
                    own[ln] = stack2
                walk(child, stack2)
            else:
                walk(child, stack)

    walk(tree, [])
    return own


def scan():
    """Return {verb: [(line, resolver), ...]} for verbs still guessing."""
    found = collections.defaultdict(list)
    for target in TARGETS:
        if not target.exists():
            continue
        tree = ast.parse(target.read_text(encoding="utf-8", errors="replace"))
        own = _owners(tree)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fn = node.func
            name = fn.id if isinstance(fn, ast.Name) else None
            if name not in RESOLVERS:
                continue
            stack = own.get(node.lineno, [])
            if not stack:
                continue
            verb = stack[-1]
            if verb in VERB_HANDLERS and verb not in CONVERTED:
                found[verb].append((node.lineno, name))
    return found


def main():
    found = scan()
    total = sum(len(v) for v in found.values())

    print("Verbs that still work out for themselves what your words mean")
    print("=" * 62)
    for verb in sorted(found, key=lambda v: (-len(found[v]), v)):
        calls = found[verb]
        order = " -> ".join(r.replace("_resolve_", "")
                            for _, r in sorted(calls))
        print(f"  {verb:22s} {len(calls)}   {order}")
    print("=" * 62)
    print(f"  still guessing : {total}")
    print(f"  budget         : {MAX_GUESSING}")
    print(f"  converted      : {len(CONVERTED)} verb(s) "
          f"{sorted(CONVERTED) if CONVERTED else ''}")
    print(f"  goal           : 0")

    if total > MAX_GUESSING:
        print(f"\nFAIL: {total} > {MAX_GUESSING}. A verb went back to guessing "
              f"at what a word means, which is how 'look cats here' and 'care "
              f"for the cats here' came to disagree. Route it through the "
              f"scoped resolver instead.")
        return 1
    if total < MAX_GUESSING:
        print(f"\nGOOD, but update the ratchet: set MAX_GUESSING = {total} "
              f"(was {MAX_GUESSING}) so it can't drift back up.")
        return 1
    print("\nOK.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
