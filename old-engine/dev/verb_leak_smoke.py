"""verb_leak_smoke - a DESIGN ratchet: nothing but the dispatcher may know
which verb the player used.

THE NUMBER THIS GUARDS IS 2, AND IT MAY ONLY EVER GO DOWN.

Why this exists, in the keeper's words, about the other ratchet:

    "The counter also lets through patches. It doesn't check *how* we got here.
     it checks *if we got there*."

They were exactly right, and it was proved within the hour. dev/raw_phrase_smoke.py
counts 41 places where a verb resolves raw text itself -- an OUTCOME. A patch
landed the same day that kept that number at 41 while making the design worse:
a second per-verb table (_HERE_IS_A_DESTINATION) rewriting the word "here" into
different text depending on which verb was running, before any verb saw the
line. The outcome counter said "no change". A fresh reader called it out
immediately as the same disease in a new place.

So this counts the DESIGN property instead:

    meaning is a function of (phrase, slot, world) -- never of the verb.

No traditional MUD or IF system rewrites the player's text differently
depending on which verb was typed. Inform declares what each grammar slot
accepts; TADS resolves a noun phrase then lets the action verify it; LPMud's
id() never varies by verb. When a helper starts asking "which verb is this?",
precedence has begun growing back per-verb -- which is the whole bug the
refactor exists to remove.

WHAT COUNTS AS A LEAK
---------------------
A function, other than the dispatcher, that:
  * reads a module-level set of canonical verb-group ids, or
  * takes a parameter named `verb` and branches on it.

That is: a function whose behaviour depends on WHICH VERB the player typed.

NOT a leak: asking whether some token is a verb at all. `verb_word_map()` was
counted at first and it flagged two functions that ask "is this word a
command?" of the player's input -- _breaks_out_of_walkthrough and
_unknown_creation_noun. Neither is handed the running verb; neither behaves
differently for pet than for adopt. Counting them would have meant exempting a
function by name every time one legitimately consulted the verb vocabulary,
and an exemption list that grows on every honest use is a check quietly going
blind. The rule that survives is about what a function RECEIVES, not what it
reads. (Verified after narrowing: it still fails on a new per-verb table, and
still demands the budget drop at this morning's code.)

Detected by walking the real syntax tree, so it cannot be dodged by moving code
around. Adding a name to EXEMPT requires a reason a person can read.

    python dev/verb_leak_smoke.py

The right way to lower this is the grammar table: one place declaring, per verb,
what each slot accepts ("adopt <animal> into <room>"). Every leak below folds
into a row of that table and stops being code. Lowering it by widening EXEMPT is
cheating, and the same failure CLAUDE.md records for the vocabulary ratchet
("Don't narrow the scan to lower the number").
"""

import ast
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox
import _sources  # noqa: E402  -- one place that knows which files to read  # noqa: E402
_sandbox.install()

import tff_vocab  # noqa: E402

# Every file the text layer lives in, not just tff_play.py.
#
# It was tff_play.py ALONE until 2026-08-26, and that was a hole of exactly the
# shape dev/raw_phrase_smoke.py's header warns about: when six buckets came out
# of tff_play in one day this count "fell" from 2 to 1, and the ratchet was
# lowered to lock in an improvement that had not happened -- the leak had
# simply walked into a file nobody was reading. Caught only because the sister
# ratchet next door carries a paragraph about the same mistake happening to it
# in August. **A split is the sneakiest way to narrow a scan**, because nobody
# edits the smoke and the number falls on its own. Add every new text module
# here IN THE SAME COMMIT, and treat a drop after a split as suspect until
# proved.
# Found by GLOB, never by hand. A hand-written list goes stale the day a new
# module appears -- and on 2026-08-26 four smokes in this suite did exactly
# that at once, three of them reporting improvements that had not happened
# because the code they counted had walked into files they did not name.
# `tff_play*.py` catches every bucket, including ones nobody has thought of
# yet. Nothing to remember, nothing to forget.
TARGETS = _sources.text_layer()

# Where dispatch legitimately happens: the one place allowed to ask "which verb
# is this?", because deciding that is its entire job.
DISPATCHER = {"_run_command", "command"}

EXEMPT = {
    "_ambiguity_reply": "picks the WORDING of a which-one-did-you-mean question "
                        "so it reads naturally for the verb that asked. It "
                        "chooses no behaviour and resolves nothing -- move it "
                        "into the grammar table's help column when that exists.",
}

# STAYS AT 2. It was briefly lowered to 1 on 2026-08-26, with a confident
# comment (now deleted) explaining that sorting `care` into its own bucket had
# carried a leak away. It had not. TARGET was a single file, the leak had moved
# into tff_play_care, and the count fell because the scan stopped looking --
# the precise mistake CLAUDE.md forbids in the words "don't narrow the scan to
# lower the number". With TARGETS widened to all ten text modules it reads 2
# again, exactly where it started.
#
# Both ratchets touched that day fell for the same trick within ten minutes of
# each other. If a number improves right after a split, that is the single
# likeliest explanation, and it should be disproved before it is celebrated.
MAX_LEAKS = 2

# Per-verb tables are ratcheted SEPARATELY, and this is the load-bearing half.
# Counting leaky FUNCTIONS alone would not have caught the patch that prompted
# this file: _swap_here_for_room already consulted _HERE_IS_A_SCOPE, so adding a
# second table (_HERE_IS_A_DESTINATION) beside it left the function count at 2 --
# unchanged, green, and the design a step worse. Measured, not assumed: the scan
# was run against the morning's code and reported the same 2.
#
# The tables are where per-verb meaning actually accumulates, one verb at a
# time, so they are what has to be counted. This morning: 1. After the patch: 2.
MAX_VERB_TABLES = 2


def _verb_group_sets(tree):
    """Module-level sets whose members are all canonical verb-group ids."""
    groups = set(tff_vocab.verb_word_map().values())
    out = {}
    for node in tree.body:
        if not (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)):
            continue
        value = node.value
        if (isinstance(value, ast.Call)
                and getattr(value.func, "id", "") == "frozenset" and value.args):
            value = value.args[0]
        try:
            members = ast.literal_eval(value)
        except (ValueError, SyntaxError):
            continue
        if (isinstance(members, (set, frozenset, tuple, list)) and members
                and all(isinstance(m, str) for m in members)
                and set(members) <= groups):
            out[node.targets[0].id] = sorted(members)
    return out


def _owners(tree):
    own = {}

    def walk(node, stack):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                stack2 = stack + [child.name]
                for ln in range(child.lineno,
                                (child.end_lineno or child.lineno) + 1):
                    own[ln] = stack2
                walk(child, stack2)
            else:
                walk(child, stack)

    walk(tree, [])
    return own


def scan():
    leaks = {}
    vsets = {}

    def note(fn, why):
        if fn in DISPATCHER or fn in EXEMPT:
            return
        leaks.setdefault(fn, set()).add(why)

    for target in TARGETS:
        if not target.exists():
            continue
        tree = ast.parse(target.read_text(encoding="utf-8", errors="replace"))
        vsets.update(_verb_group_sets(tree))
        own = _owners(tree)
        _scan_tree(tree, vsets, own, note)
    return leaks, vsets


def _scan_tree(tree, vsets, own, note):
    for node in ast.walk(tree):
        stack = own.get(getattr(node, "lineno", -1))
        if isinstance(node, ast.Name) and node.id in vsets and stack:
            note(stack[-1], node.id)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if any(a.arg == "verb" for a in node.args.args):
                # only if it actually BRANCHES on it
                for sub in ast.walk(node):
                    if isinstance(sub, (ast.Compare, ast.If)) and any(
                            isinstance(x, ast.Name) and x.id == "verb"
                            for x in ast.walk(sub)):
                        note(node.name, "branches on its `verb` argument")
                        break


def main():
    leaks, vsets = scan()
    total = len(leaks)

    print("Things outside the dispatcher that know which verb you used")
    print("=" * 62)
    for fn in sorted(leaks):
        print(f"  {fn:26s} {', '.join(sorted(leaks[fn]))}")
    print("=" * 62)
    if vsets:
        print("  per-verb tables in the module:")
        for name, members in sorted(vsets.items()):
            print(f"     {name:26s} {members}")
    print(f"  leaks         : {total}   (budget {MAX_LEAKS})")
    print(f"  per-verb tables: {len(vsets)}   (budget {MAX_VERB_TABLES})")
    print(f"  goal          : 0 and 0 -- one grammar table declaring each "
          f"verb's slots")

    if len(vsets) > MAX_VERB_TABLES:
        print(f"\nFAIL: {len(vsets)} per-verb tables > {MAX_VERB_TABLES}. A new "
              f"table means a word just started meaning different things "
              f"depending on which verb was typed. That is precedence growing "
              f"back one verb at a time, and it is invisible to any counter "
              f"that only looks at outcomes. Declare the slot instead.")
        return 1
    if len(vsets) < MAX_VERB_TABLES:
        print(f"\nGOOD, but update the ratchet: set MAX_VERB_TABLES = "
              f"{len(vsets)} (was {MAX_VERB_TABLES}).")
        return 1
    if total > MAX_LEAKS:
        print(f"\nFAIL: {total} > {MAX_LEAKS}. Something new decides what a word "
              f"means by looking at which verb is running. That is how "
              f"'look cats here' and 'care for the cats here' came to disagree, "
              f"and an outcome counter cannot see it. Declare the verb's slots "
              f"instead of branching on its name.")
        return 1
    if total < MAX_LEAKS:
        print(f"\nGOOD, but update the ratchet: set MAX_LEAKS = {total} "
              f"(was {MAX_LEAKS}) so it can't drift back up.")
        return 1
    print("\nOK.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
