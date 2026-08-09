# Refusals should be recognised by name, not by their wording

> **Who wrote this.** Claude wrote it, for the next Claude, after finding the
> problem while taking the last hardcoded word list out of the code on
> 2026-08-09. Rozaya asked for it to be written down rather than built that
> day. Nothing here is decided. Being written down is not evidence that it is
> right.

## The problem, in one line

Two places in the game work out whether a reply was a refusal by **reading its
English**, and that English lives in a file the player is encouraged to edit.

## Where

`tff_play.py:_NONACTION_STEMS` and `tff_playlog.py:_STUCK_MARKERS`, both
currently exempt in `dev/vocab_surfacing_smoke.py` as "matches the game's own
refusal replies". They hold phrases like:

    "i couldn't find"    "did you mean"    "i don't know the word"
    "there's no room"    "i don't see"     "i didn't understand"

Those are matched against the reply the game just produced.

`_NONACTION_STEMS` decides whether the success sound plays — a refusal should
not chime as though something happened. `_STUCK_MARKERS` decides whether a
command is written to the play log as **stuck**, which is the single most
useful bug-finding signal this project has: `[r for r in rows if r['stuck']]`
against a real park is a ready-made list of things that failed a person.

## Why it is not theoretical

The wording is in `user_data/text/announcements.txt`, which is the file the
player opens to reword what the park says. Verified 2026-08-09:

    miss_creature_generic: I couldn't find '{token}'. Try a creature's name...
    dym_creature: I couldn't find '{token}'. Did you mean {options}?

Reword any of those so it no longer begins "I couldn't find" and the game
stops recognising its own refusal.

## What breaks, and how quietly

- The success sound plays on a failure. Annoying, noticed immediately.
- **The stuck log stops recording that command.** Nothing errors. The stuck
  list simply gets shorter — which looks exactly like the game getting
  better.

The second is the one that matters. It is a silent failure in the instrument
used to find every other failure, and it fires precisely when somebody has
been doing the thing this project most wants them to do: making the words
their own.

It has also become more likely, not less. As of 2026-08-09 every player-facing
word list is editable, so there is more reason than ever to go and reword
things.

## The shape of the fix

Every one of those messages already has a **name**: `miss_creature_generic`,
`dym_creature`, `dym_meter`, and so on. A name does not change when the
sentence is reworded.

So: ask *which message was sent*, not *what the message said*.

Concretely, the layer that produces replies (`_say` and friends) would have to
carry the key it used back out alongside the text, and the two consumers would
check the key against a set of refusal keys instead of substring-matching
prose.

## Why it was not done the day it was found

It is not a one-sitting job. A great many places produce replies, and the
return shape of the thing that says them would change. Doing it badly — for
instance threading the key through only the paths that were easy — would leave
the two detectors half on names and half on wording, which is worse than
either, because the failure would then depend on which message you reworded.

## Open questions

- Does the key need to come back from every reply, or only from refusals?
  Only-refusals is a smaller change and may be enough for both consumers.
- Are there other places matching on shipped wording? The two above were found
  by reading the surfacing guard's exemption list. Nobody has swept for
  others.
- Should `announcements.txt` warn, near those specific lines, that the game
  reads them back? A comment is not a fix, but it is cheap and it is honest
  in the meantime.

## What to do first

Sweep for other wording-matchers before designing anything. If those two are
the only ones, an only-refusals key is probably enough. If there are ten, the
answer is likely different.
