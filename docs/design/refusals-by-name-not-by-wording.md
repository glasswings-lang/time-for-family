# Refusals should be recognised by name, not by their wording

> **Who wrote this.** Claude wrote it, for the next Claude, after finding the
> problem while taking the last hardcoded word list out of the code on
> 2026-08-09. The keeper asked for it to be written down rather than built that
> day. Nothing here is decided. Being written down is not evidence that it is
> right.
>
> **BUILT 2026-08-09**, on the keeper's say-so, in the shape sketched below. What
> landed is at the bottom, under "What was actually done" — including the two
> places where the built thing differs from this sketch, and the one thing
> found by the sweep that was left alone.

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
- ~~Are there other places matching on shipped wording?~~ **Swept 2026-09-02.
  One found: the OUTCOME cues in `tff_play_sound.sound_cue_for`.** Half that
  file was already right -- `_reply_is_nonaction` asks by key and falls back
  to words -- and the positive cues underneath it read English only, so
  rewording "Welcomed {names}..." made the welcome sound stop. Fixed the same
  way, with `keys_saying`/`turn_said_any`, and guarded by
  `dev/sound_by_name_smoke.py`.

  **How the sweep was done, since the answer is only as good as that:** grep
  the live modules for an English phrase tested against a reply-shaped name
  (`in reply`, `in rl`, `in low`, `.startswith`), then read each hit to sort
  the ones parsing what a PLAYER TYPED (legitimate -- that is what
  `park_words/` is for) from the ones reading what the PARK SAID. Then the
  same over `*.pyw`, `tff_carer`, `tff_server`, `tff_term`, and finally every
  read of `DEFAULT_ANNOUNCEMENTS` outside `tff_announcements` itself. Only
  `keys_saying` reads the shipped text to decide anything, and doing that
  once at import is the whole point of it.
- Should `announcements.txt` warn, near those specific lines, that the game
  reads them back? A comment is not a fix, but it is cheap and it is honest
  in the meantime.

## What to do first

Sweep for other wording-matchers before designing anything. If those two are
the only ones, an only-refusals key is probably enough. If there are ten, the
answer is likely different.

---

## What was actually done — 2026-08-09

### The sweep first, as this doc asked

Every non-test module was read for anything matching on the game's own reply.
The two known ones were the only two *refusal* detectors. But the sweep found
a third thing, and it is worth knowing about:

**`sound_cue_for` picks the sound by reading the reply's English throughout** —
not just the refusal check, but the happy ones too (`"litter arrived"`,
`"welcomed"`, `"settles under your hand"`, `"expecting"`). Those phrases live
in announcements.txt exactly like the refusals do.

**Left alone deliberately.** The refusal half of that function is fixed (it
goes through `_reply_is_nonaction`, which now asks by name), so a reworded
refusal no longer chimes. The positive half means a reworded *success* plays
no sound, or the wrong one — noticed immediately, fixed by nobody's silence,
and not the failure this piece of work was about. Fixing it properly means
mapping a few hundred message keys to five sound cues, which is a different
and much larger job. **It is the obvious next step if anyone wants one.**

### The mechanism

`_say` in `tff_play_core.py` notes the key of every line it produces, in
`_TURN_KEYS`. `command()` clears that list at the outermost level — the same
depth rule, and for the same reason, as the one-load-per-turn cache it sits
beside. Both consumers then ask `turn_said_any(...)`.

Two answers to this doc's own open questions:

- **Only-refusals was enough**, as suspected. Nothing had to change shape:
  `_say` was already the single chokepoint, so no return type moved and no
  call site was touched. That is why this turned out to be a one-sitting job
  after all.
- **Which keys are refusals is worked out, not hand-listed.** `keys_saying()`
  runs the existing stem lists over `DEFAULT_ANNOUNCEMENTS` — the wording in
  the **code** — once, at import. 49 keys for the sound, 32 for the play log.
  A new refusal message written in the usual house style is classified for
  free. Reading the *shipped defaults* is the whole trick: they can't be
  edited, so the classification is fixed, and after that it travels with the
  key rather than the sentence.

### The wording match stayed, behind the keys

Both detectors are now `by-key OR by-wording`. That is not the half-and-half
this doc warned against — it can only ever catch *more*, never fewer. A
handful of refusals are still plain strings in the code rather than lines in
the words file, and **a string in the code can't be reworded**, so reading it
is safe forever. Belt and braces, with the braces doing the work.

### The play log

`tff_playlog.record()` takes `stuck=` from the caller now. Left out, it falls
back to reading the reply — which is right for the log readers
(`dev/replay_log.py`, `dev/play_episodes.py`), because a line already written
to disk doesn't remember which message made it.

### Pinned by

`dev/reworded_refusals_smoke.py`. It rewords all 50 refusal lines into prose
sharing no words with the stems, **checks that this really does defeat the old
plain-wording match** (or the test would pass for the wrong reason), and then
demands the park know them anyway. Verified against the pre-fix code first:
**6 checks fail**, 4 of them stuck-flag losses.

### One thing noticed, not changed

An unknown name after `pet` (`pet Zzz`) is read as a species the park hasn't
been taught, and it offers to learn. That is not logged as stuck and never
was — "i don't know 'X' yet" isn't in the stuck markers, only "i don't know
the *word*". Probably right: it's an offer, not a wall. Recorded because it
looks like a gap until you see the reply.
