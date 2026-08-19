"""raw_phrase_smoke - a RATCHET on verbs that guess at what a word means.

THE NUMBER THIS GUARDS IS 41, AND IT MAY ONLY EVER GO DOWN.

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
import _sandbox  # noqa: E402
_sandbox.install()

TARGET = ROOT / "tff_play.py"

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
    tree = ast.parse(TARGET.read_text(encoding="utf-8", errors="replace"))
    own = _owners(tree)
    found = collections.defaultdict(list)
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
