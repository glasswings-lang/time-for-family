"""group_typo_smoke - a mistyped word inside a group must ASK, not wall.

Guards the fix for a wall the keeper hit on four separate nights. From the play log,
read as episodes rather than single commands:

    > look meaters   "I couldn't find a meter called 'meaters'. Did you mean
                      meters? Say it again and I'll top it up"
    > look meeters   (mistyped the correction; same wall)
    > look food      gave up, asked a completely different way

and the same shape for `look all belovid`, `see all mail glimmers`,
`pet all the baby browniesl`. Once a phrase is group-SHAPED ('all ...'),
resolution goes through _resolve_group_filters, which only ever RETURNED a
sentence listing the filters you could have used. A sentence you cannot answer
is a dead end -- which is exactly why CLAUDE.md's rule is that every did-you-mean
must RAISE _DidYouMean, and why an answerable one must contain "yes" and be
resolvable by saying it.

What this pins (not the wording -- that stays editable in announcements.txt):

  1. each real typo from the log gets a suggestion, not a flat refusal;
  2. the suggestion is ANSWERABLE -- it contains "yes", and saying `yes`
     actually resolves it and runs the command the player meant;
  3. a word that is nothing like any group word still gets the plain reply
     (no wild guessing);
  4. the correctly-spelled forms are untouched.

Exercised through command() WITH a player name, because the console always
passes --name and pending did-you-mean state is stored per player -- a fix and
a test that both use the nameless path would agree with each other and still be
broken for the only person who plays.
"""

import pathlib
import random
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
import _sandbox  # noqa: E402
_sandbox.install()

import tff_play  # noqa: E402

WHO = "tester"

# (typo, the word it should be offered) -- every one taken from the real log.
TYPOS = [
    ("look all belovid", "beloved"),
    ("look all meeters", "meters"),
    ("look all meaters", "meters"),
    ("pet all the baby browniesl", "brownies"),
]

NONSENSE = ["look all zzzqqwx", "look all frobnicate"]

SPELLED = ["look all beloved", "look all meters"]


def _fresh(tmp, n):
    """A park with a couple of species in rooms, so groups have members."""
    save = str(pathlib.Path(tmp) / f"park{n}.json")
    tff_play.command(save, "adopt cats", who=WHO)
    tff_play.command(save, "adopt brownies", who=WHO)
    return save


def main():
    tmp = _sandbox.save_path("x")
    tmp = pathlib.Path(tmp).parent
    fails = []
    n = 0

    for cmd, want in TYPOS:
        n += 1
        random.seed(5)
        save = _fresh(tmp, n)
        reply = tff_play.command(save, cmd, who=WHO)
        low = reply.lower()
        if want not in low:
            fails.append(f"{cmd!r}: never suggested {want!r} -- got {reply[:110]!r}")
            continue
        if "yes" not in low:
            fails.append(f"{cmd!r}: suggestion isn't answerable (no 'yes') "
                         f"-- got {reply[:110]!r}")
            continue
        # ...and saying yes must actually DO it.
        after = tff_play.command(save, "yes", who=WHO)
        if not after.strip():
            fails.append(f"{cmd!r}: 'yes' produced an empty reply")
        elif "did you mean" in after.lower() or "couldn't tell" in after.lower():
            fails.append(f"{cmd!r}: 'yes' didn't resolve it -- got {after[:110]!r}")

    for cmd in NONSENSE:
        n += 1
        random.seed(5)
        save = _fresh(tmp, n)
        reply = tff_play.command(save, cmd, who=WHO)
        if "did you mean" in reply.lower():
            fails.append(f"{cmd!r}: guessed at a word that means nothing "
                         f"-- got {reply[:110]!r}")
        if not reply.strip():
            fails.append(f"{cmd!r}: empty reply")

    for cmd in SPELLED:
        n += 1
        random.seed(5)
        save = _fresh(tmp, n)
        reply = tff_play.command(save, cmd, who=WHO)
        if "did you mean" in reply.lower() or "couldn't tell" in reply.lower():
            fails.append(f"{cmd!r}: a correctly spelled group broke "
                         f"-- got {reply[:110]!r}")

    if fails:
        print("FAIL")
        for f in fails:
            print("  -", f)
        return 1
    print(f"OK - {len(TYPOS)} real typos suggest-and-resolve, "
          f"{len(NONSENSE)} nonsense words stay plain, "
          f"{len(SPELLED)} spelled forms untouched.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
