"""orphan_messages_smoke - a RATCHET on messages the game can no longer say.

announcement_registry_smoke guards one direction: every line the code speaks
must be in the messages file, so nothing is trapped in Python. This guards the
other direction, which nothing did.

    "I don't want to keep stumbling on them"

A third of announcements.txt is text the game cannot reach. When the wxPython
GUI was retired, its announcement plumbing (`announce_event`) went with it --
and every message that plumbing fired stayed behind, registered, documented, and
unreachable. "Settings saved." "Time paused." "{name} is now an elder." "While
you were away, new pairs formed." All still sitting in the file a person opens to
reword what the park says to them.

That is worse than clutter. Rewording one of them does nothing, with no
indication why, which is a slow and private kind of confusion: you conclude the
file doesn't work.

WHAT THIS DOES, and deliberately does not do. It does not delete anything --
these are the keeper's own editable text and some are wanted back when the
events they describe get re-announced. It pins the COUNT. A new orphan fails
this test, so the pile cannot grow quietly the way it grew the first time. When
some get wired up or removed, lower the number; the failure message says so.

The count is a ceiling, not a target. It should only ever go down.

Run from the project root:   python dev/orphan_messages_smoke.py
Reads source only; touches nothing. Exit 0 = clean.
"""

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Never touch the real player's user_data -- see dev/_sandbox.py.
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_announcements as A  # noqa: E402

# Measured 2026-08-03, all of them stranded by the GUI retirement. Lower this
# as they get wired up or retired; never raise it to make a run pass.
#
# 53 -> 48 on 2026-08-14: the whole dig cluster, and the first batch where the
# answer was "retire" rather than "wire up". They were a SECOND set of messages
# for an event the text game already speaks (dig_nothing / dig_no_left were
# near-namesakes of the live dig_nothing_found / dig_no_digs_left), so wiring
# them up would have doubled the wording, not restored anything. What they said
# that the live ones had stopped saying -- which find was a treasure or an
# object, and its description -- was put back instead. See dev/dig_finds_smoke.
ALLOWED_ORPHANS = 46


def orphans():
    """Registered message ids that no shipping module ever names.

    Counts literal occurrences across the game's own modules -- dev/ is
    excluded on purpose, since a message only a test mentions is still one the
    player can never hear.

    The question asked is "does any module OTHER than tff_announcements name
    this key" -- because tff_announcements is where a message is declared, and
    naming it there is not using it. That is exact.

    It used to count hits across every module including tff_announcements and
    call anything with two or fewer an orphan, on the reasoning that two is the
    floor: the entry plus its placeholder-docs line. That floor was wrong for a
    whole family of messages. The walkthrough questions are loaded by
    `_ask_prompt`, which needs no placeholder docs, so each one had exactly two
    hits -- its entry, and its real use in `_SPECIES_QUESTIONS`. All 24 of them
    counted as messages the game can never say, while the game was busily
    saying them. Found when twelve questions were added and the ratchet
    reported twelve new orphans that were nothing of the sort.
    """
    src = ""
    for f in sorted(ROOT.glob("*.py")):
        if f.name == "tff_announcements.py":
            continue
        src += f.read_text(encoding="utf-8", errors="replace")
    out = []
    for key in A.DEFAULT_ANNOUNCEMENTS:
        if not re.search(r'["\']' + re.escape(key) + r'["\']', src):
            out.append(key)
    return sorted(out)


def main():
    found = orphans()
    total = len(A.DEFAULT_ANNOUNCEMENTS)
    print(f"messages the game can no longer say: {len(found)} of {total}")

    # A ratchet that can't detect anything is a ratchet that passes forever.
    # Prove the check FIRES before believing its number, by registering a
    # message nothing calls and confirming it is spotted.
    canary = "_orphan_smoke_canary"
    A.DEFAULT_ANNOUNCEMENTS[canary] = "Nothing says this."
    try:
        caught = canary in orphans()
    finally:
        A.DEFAULT_ANNOUNCEMENTS.pop(canary, None)
    if not caught:
        print("  FAIL  the check cannot spot a known orphan -- it is blind")
        return 1
    print("  ok    positive control: a planted orphan is spotted")

    if len(found) > ALLOWED_ORPHANS:
        new = len(found) - ALLOWED_ORPHANS
        print(f"\n  FAIL  {new} NEW orphan(s). A message nothing calls is text "
              f"the player can reword to no effect.")
        print("        Either call it, or remove it. Do not raise "
              "ALLOWED_ORPHANS to make this pass.")
        print("        Current list:")
        for k in found:
            print("          " + k)
        return 1

    if len(found) < ALLOWED_ORPHANS:
        print(f"\n  ok    down from {ALLOWED_ORPHANS} to {len(found)} -- "
              f"please set ALLOWED_ORPHANS = {len(found)} in this file.")
        return 0

    print(f"  ok    holding at {ALLOWED_ORPHANS}; none of them is new")
    return 0


if __name__ == "__main__":
    sys.exit(main())
