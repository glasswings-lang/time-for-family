"""grammar_sheet_smoke - the readable sheet has to stay true.

tff_grammar.py holds one row per verb: what it takes, and an example. It prints
as docs/grammar.txt, which is the first artifact in this project a non-coder can
read to check the design. The keeper, on the ratchet built earlier the same day:

    "The counter also lets through patches. It doesn't check *how* we got here.
     it checks *if we got there*."

A sheet answers that -- but only while it's true. A description of the code can
drift out of date silently, and a stale sheet is worse than none, because it
looks like documentation. So this holds it honest three ways:

  1. every verb the game dispatches has a row, and every row names a real verb
     -- a new verb cannot be added without appearing on the sheet;
  2. every row's EXAMPLE is run against a real park, and must not come back
     "I don't understand" or "I don't know the word" -- a shape that stops
     being true is caught by the game itself;
  3. docs/grammar.txt matches what the table renders now, so the committed sheet
     is never behind the code;
  4. every SLOT TYPE is exercised -- the command is built FROM the declaration
     (declared types, declared order, declared prepositions) and run, so a row
     that lies about what it takes fails. Verified against five deliberate
     lies: give claiming a room-kind, expand claiming an animal-kind, accepts
     claiming an animal-kind, convert claiming the wrong joining word, and go
     claiming an animal-kind. All five caught.

What check 4 does NOT do: prove a verb REFUSES an undeclared type. That needs a
negative example per type per verb, and a verb quietly accepting more than it
advertises is a far smaller harm than one advertising what it can't do. Worth
adding when the verbs actually read their slots from here rather than parsing
for themselves (dev/raw_phrase_smoke.py counts 41 places where they still do).

Regenerate the sheet with:   python tff_grammar.py > docs/grammar.txt
"""

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_grammar  # noqa: E402
import tff_play  # noqa: E402
import tff_vocab  # noqa: E402

SHEET = ROOT / "docs" / "grammar.txt"
WHO = "tester"

# Replies that mean the game did not understand the shape at all. A refusal
# ("you need 2 more sticks") is a fine answer to an example -- it means the verb
# parsed and the world said no. Not understanding is the failure.
NOT_UNDERSTOOD = (
    "i don't know the word", "i didn't understand", "i don't understand",
    "i didn't catch a command",
)


def _stock_the_park(save):
    """A throwaway park with one room and one animal, for the examples to use.

    Returns (room_name, creature_name), or (None, None). Digging is a dice roll
    and a fresh park is empty, so keep trying rather than assuming one pass is
    enough -- a scenario that silently fails to exist makes every check below
    pass for the wrong reason.
    """
    import random
    tff_play.command(save, "go to the park", who=WHO)
    for attempt in range(16):
        random.seed(attempt)
        tff_play.command(save, "dig 100", who=WHO)
        reply = tff_play.command(save, "build an indoor room", who=WHO)
        if "can't build" not in reply.lower():
            break
    tff_play.command(save, "adopt cats", who=WHO)
    st = tff_play._load(save)
    for r in st.get("rooms", []):
        for c in r.get("creatures", []):
            return r.get("name"), c.get("name")
    return None, None


def _dispatched_groups():
    """Every verb group tff_play actually branches on, read from its syntax."""
    src = (ROOT / "tff_play.py").read_text(encoding="utf-8", errors="replace")
    body = src[src.find("def _run_command("):]
    groups = set(re.findall(r'_g\s*==\s*"([a-z_]+)"', body))
    for inner in re.findall(r"_g in \(([^)]*)\)", body):
        groups |= set(re.findall(r'"([a-z_]+)"', inner))
    # handled before the main chain, but just as real
    groups |= set(re.findall(r'verb_word_map\(\)\.get\(verb\) == "([a-z_]+)"', src))
    return groups


def main():
    fails = []
    known = set(tff_vocab.verb_word_map().values())
    table = set(tff_grammar.VERBS)

    # 1. completeness, both directions
    dispatched = _dispatched_groups()
    if not dispatched:
        print("FAIL - couldn't read the dispatch table out of tff_play.py, so "
              "this smoke is NOT reporting that the sheet is complete.")
        return 1
    for group in sorted(dispatched - table):
        fails.append(f"the game dispatches {group!r} but it has no row in "
                     f"tff_grammar.VERBS -- it would be missing from the sheet")
    # Every heading on the sheet is a word somebody can TYPE. The group id
    # heads the row, and most ids are also words -- but 'remove_room' and
    # 'pause_time' are not, and 'checkrules' never was either, so the sheet a
    # non-coder reads to learn what she can say was telling her to type three
    # things the park does not understand. A row says `word` where the two
    # differ. Checked here rather than left to whoever adds the next verb,
    # because this same file already records the omission happening twice.
    for group in sorted(table):
        head = tff_grammar.VERBS[group].get("word") or group
        if head not in tff_vocab.verb_word_map():
            fails.append(f"the sheet heads {group!r} with {head!r}, which is "
                         f"not a word the park knows -- a reader who types it "
                         f"gets 'I don't know the word'. Add a 'word' to the "
                         f"row naming one a player really types.")
    for group in sorted(table - known):
        fails.append(f"tff_grammar.VERBS has a row for {group!r}, which isn't a "
                     f"verb the game knows")

    # 2. every example still works -- against a real park, for real.
    save = _sandbox.save_path("grammar.json")
    room, creature = _stock_the_park(save)
    if not room or not creature:
        print("FAIL - couldn't build a park with a room and an animal in it, "
              "so the examples below prove nothing.")
        return 1
    fill = {"room": room, "creature": creature, "animal": "cat"}

    # The park as built, before any example or probe has touched it. Both loops
    # restore it first: they RENAME and CONVERT things, and captured any later
    # the baseline is already a renamed, re-typed park -- which reported adopt
    # and move as lying when the real problem was that 'Cosy Corner' had been
    # turned outdoor by convert's example three verbs earlier.
    baseline = pathlib.Path(save).read_text(encoding="utf-8")

    for group in sorted(table):
        pathlib.Path(save).write_text(baseline, encoding="utf-8")
        example = tff_grammar.VERBS[group].get("example")
        if not example:
            fails.append(f"{group!r} has no example, so nothing checks its shape")
            continue
        try:
            example = example.format(**fill)
        except (KeyError, IndexError):
            fails.append(f"{group!r}: example {example!r} uses a placeholder "
                         f"this smoke doesn't fill in")
            continue
        try:
            reply = tff_play.command(save, example, who=WHO)
        except Exception as exc:                      # pragma: no cover
            fails.append(f"{group!r}: example {example!r} raised "
                         f"{type(exc).__name__}: {exc}")
            continue
        low = (reply or "").lower()
        # "Say: rename <creature or room> to <new name>" is the game telling
        # you the SHAPE is wrong -- which is precisely what this check is for,
        # and it slipped through at first because it isn't a refusal and isn't
        # an unknown word. Measured: breaking rename's example to 'rename X
        # into Y' and give's to 'give X a pebble' both passed until this went
        # in. Keyed on the example's own first word, so a verb reached by a
        # synonym ('remember' for nickname) is matched too.
        typed = example.strip().split(" ")[0].lower()
        if not low.strip():
            fails.append(f"{group!r}: example {example!r} answered with nothing")
        elif any(m in low for m in NOT_UNDERSTOOD):
            fails.append(f"{group!r}: example {example!r} isn't understood any "
                         f"more -- the shape on the sheet has gone stale: "
                         f"{reply[:100]!r}")
        elif f"say: {typed}" in low and not tff_grammar.VERBS[group].get("prompts"):
            fails.append(f"{group!r}: example {example!r} was answered with the "
                         f"verb's own syntax help, which means the shape on the "
                         f"sheet is not the shape the verb wants: {reply[:100]!r}")
        tff_play.command(save, "cancel", who=WHO)   # never leave a walkthrough open

    # 4. THE SLOT TYPES THEMSELVES.
    #
    # Checks 1-3 prove the sheet is complete, current, and that its hand-written
    # examples work. None of them prove the sheet tells the TRUTH about types:
    # it could say `move` takes a <creature> when the verb only ever accepts a
    # room, and every earlier check would pass.
    #
    # So build the command FROM the declaration -- one real value per declared
    # slot type, in the declared order, with the declared prepositions -- and
    # run it. If the row says <group> to <room>, this types 'move all the cats
    # to Indoor 1'. A row that lies about what it takes fails here.
    #
    # Positive direction only, deliberately. Proving a verb REFUSES an
    # undeclared type would need a negative example per type per verb, and a
    # verb that quietly accepts more than it advertises is a much smaller harm
    # than one that advertises what it can't do. Worth adding when the verbs
    # actually read their slots from here.
    def _samples():
        """Fresh values every probe -- the probes CHANGE the park.

        Read once up front, the rename probe renamed the room to 'Cosy Corner'
        and every later probe then referred to a room that no longer existed:
        seven verbs reported as lying about their types when the only thing
        wrong was the test's own stale sample.
        """
        st = tff_play._load(save)
        rm = cr = None
        for r in st.get("rooms", []):
            rm = rm or r.get("name")
            for c in r.get("creatures", []):
                cr = cr or c.get("name")
        return {
            "creature": cr or creature, "group": "all the cats",
            "room": rm or room, "place": "the village", "animal": "cat",
            "roomtype": "indoor", "meter": "water", "thing": "a pebble",
            "allmeter": "all water",
            "number": "2", "text": "snorgle", "direction": "out",
                "onoff": "off", "letter": "c", "known": "pet",
        }

    def _typed_word(group):
        """A word a player can actually TYPE for this verb group.

        The probe used the group id as the verb, which holds only while every
        id happens to also be a word somebody types. 'remove_room' is not one:
        its words are 'remove' and 'dismantle'. So the probe for it read
        "remove_room Indoor 1", the park said "I don't know the word
        'remove_room'", and the sheet was blamed for a declaration that was
        perfectly correct.

        The row's own `word` wins -- it is what the sheet prints, so it is
        what a reader will type. Then the id where it IS a word, so every
        probe that already worked is unchanged; then the shortest word
        mapping to the group ('remove' over 'dismantle'/'removing').
        """
        declared = tff_grammar.VERBS[group].get("word")
        if declared:
            return declared
        words = sorted((w for w, g in tff_vocab.verb_word_map().items()
                        if g == group), key=lambda w: (len(w), w))
        return group if group in words else (words[0] if words else group)

    for group in sorted(table):
        pathlib.Path(save).write_text(baseline, encoding="utf-8")
        samples = _samples()
        row = tff_grammar.VERBS[group]
        if row.get("prompts"):
            continue           # answers with help by design; check 2 covers it
        if not row["slots"]:
            continue           # nothing declared to verify
        parts, unknown = [_typed_word(group)], []
        for prep, kind, _required in row["slots"]:
            first = kind.split("|")[0]
            value = samples.get(first)
            if value is None:
                unknown.append(first)
                break
            parts.append(("%s %s" % (prep, value)) if prep else value)
        if unknown:
            fails.append(f"{group!r} declares slot type {unknown[0]!r}, which "
                         f"this smoke has no sample for -- so that slot is "
                         f"unverified. Add one to `samples`.")
            continue
        probe = " ".join(parts)
        try:
            reply = tff_play.command(save, probe, who=WHO)
        except Exception as exc:                      # pragma: no cover
            fails.append(f"{group!r}: {probe!r} (built from the sheet) raised "
                         f"{type(exc).__name__}: {exc}")
            continue
        low = (reply or "").lower()
        # A wrong slot type does not produce "I don't understand" -- the verb
        # parses fine and then can't resolve the value, so it QUOTES IT BACK.
        #   give <roomtype>  -> "You haven't got indoor to give."
        #   expand <animal>  -> "There's no room called 'cat'."
        # Both slipped through when this only looked for misunderstanding, and
        # a plain "any refusal fails" rule is useless because honest refusals
        # are everywhere ("you need 2 more sticks", "resting after a litter").
        # The discriminator is the value coming back unfound: we fed a REAL
        # example of the declared type, so if the verb can't find it, the
        # declaration is wrong.
        # NOTE the trailing space on "there's no ". Without it the marker is a
        # prefix of "there's nothing", and `take`'s honest and correct reply --
        # "There's nothing in Indoor 1 to pick up" -- was read as the verb
        # failing to resolve a room it had resolved perfectly well. A marker
        # that matches the start of a different word is a false accusation, and
        # this one accused a correct declaration (2026-09-01).
        unresolved = ("haven't got", "no room called", "couldn't find",
                      "no creature called", "doesn't accept", "there's no ")
        fed = [v for _p, k, _r in row["slots"]
               for v in [samples.get(k.split("|")[0], "")] if v]
        quoted_back = any(m in low for m in unresolved) and any(
            v.lower() in low for v in fed)
        if any(m in low for m in NOT_UNDERSTOOD) or f"say: {_typed_word(group)}" in low:
            fails.append(f"{group!r}: the sheet says it takes "
                         f"{tff_grammar.shape(group)!r}, but typing that -- "
                         f"{probe!r} -- isn't accepted: {reply[:100]!r}")
        elif quoted_back:
            fails.append(f"{group!r}: the sheet says it takes "
                         f"{tff_grammar.shape(group)!r}, but given a real one "
                         f"({probe!r}) the game couldn't find it -- so that's "
                         f"not the type it wants: {reply[:100]!r}")
        tff_play.command(save, "cancel", who=WHO)

    # 3. the committed sheet matches the table
    rendered = tff_grammar.render_sheet(tff_vocab.verb_word_map())
    if not SHEET.exists():
        fails.append(f"{SHEET.relative_to(ROOT)} doesn't exist -- regenerate it: "
                     f"python tff_grammar.py > docs/grammar.txt")
    else:
        on_disk = SHEET.read_text(encoding="utf-8")
        if on_disk.replace("\r\n", "\n") != rendered.replace("\r\n", "\n"):
            fails.append(f"{SHEET.relative_to(ROOT)} is out of date -- the sheet "
                         f"a person reads no longer matches the table the game "
                         f"uses. Regenerate: python tff_grammar.py > "
                         f"docs/grammar.txt")

    if fails:
        print("FAIL")
        for f in fails:
            print("  -", f)
        return 1
    print(f"OK - {len(table)} verbs, every one dispatched, every example still "
          f"understood, and docs/grammar.txt matches the table.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
