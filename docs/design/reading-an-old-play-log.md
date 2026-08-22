# Reading an old play log without inventing a bug list

**Written 2026-08-21, after a session that spent hours doing it wrong.**

`user_data/*.play.jsonl` is the highest-yield bug-finding loop in this project.
It is also a **historical document**, and every trap below comes from forgetting
that. Read this before you replay one.

## The four things a stuck command might be

A line flagged `stuck: true` means the reply looked like friction. It does NOT
mean the parser is broken. It can be any of:

1. **A bug.** The rare, valuable case.
2. **Already fixed.** The log below spans 2026-07-17 to 2026-08-20 — and there
   are 187 commits after 2026-07-28 alone. Roughly half the distinct stuck
   commands from that log already work.
3. **Somebody else's turn.** Seven players have acted in that park (Moss,
   Larch, Quill, Writer, Claude, Wren, Sage). The play log does not record
   `who`, though `command()` is handed it. About 8% of those turns are not the
   keeper's, and a kin's leaked tool call (`read_file memory/x.md`) reads
   exactly like a person being frustrated.
4. **A word the keeper can simply teach.** `teach fuss = pet`, `teach purr at =
   pet`. "I don't know the word X" is an invitation, not always a defect.

## Check the date before believing anything

The single highest-value move. `git log -S '<the code>'` and compare against the
line's `t`. A worked example from the session that prompted this:

`purr` on 2026-07-22 answered "I don't know the word 'purr'". Emotes landed
2026-07-25 (`9708fda`). By the time anyone looked, the complaint was a month
stale and the feature existed. The same log's 2026-07-28 `purr` returned a room
description, which is neither behaviour — that park's server was running code
older than its own save. **Check commit time against server-restart time.**

## The park has to be the right park

Fixed 2026-08-21: every logged line now carries a `park` id, and
`dev/replay_log.py` says so before it runs when the log and the park disagree.
Lines written before that carry none, which means UNKNOWN, never mismatch.
Replaying an old log against a rebuilt park fails on every deleted room, and
that output reads exactly like a list of parser faults.

## Do not classify replies by pattern-matching them

Three separate measuring mistakes in one session, all the same shape:

- Counting every occurrence of a marker word, so a small model repeating
  "spiral" eleven times outscored one that meant it.
- Treating "answerable" as "contains the word yes", which missed the entire
  second suggestion form ("say it again naming just one").
- **Scoring `look meaters` as WORKING**, because its reply — a confident
  description of an AI called Ter — contained no refusal words. That was the
  worst bug in the park, and the classifier called it a success.

A reply with no refusal in it is not the same as a correct reply. Read the
replies. The log already contains them; nothing has to be re-run to see them.

## Attribution, until the log carries `who`

`<save>.feed.jsonl` records `who` and the command text (as `> command`), with no
timestamp. Match on the command text to find out whose turn it was. Clumsy, and
the real fix is a `who` field on the log itself — same shape as the `park` fix,
not yet done.

## What was confirmed, and what happened to it

**Kept current on purpose.** This file's whole argument is that a stale list
reads as a bug list, so leaving my own stale list at the bottom of it would be
a poor joke. If you fix one of these, move it up.

Fixed 2026-08-21/22:
- **a creature's name matching inside an ordinary word.** `look meaters` gave a
  straight-faced description of an AI called Ter; `refill meaters` *petted* him
  and reported success. Three places had the same one-line test, which is why
  fixing two of them looked exactly like fixing none.
- **ambiguity always asks now**, reading out at most three names and saying how
  many matched. An earlier pass replaced the question with "give me more of the
  name" past three, which made a perfectly good four-name choice vaguer AND hid
  one of the four.
- **the park no longer blames a word it knows -- for emotes and joining words.**
  `purr at Piper` said it did not know "purr" one line after purring. And `the
  night sky` offered `teach the = ...`, an offer `teach()` would refuse, and the
  doorway to a real incident where a park had 'the' learned as a verb.
- **`go to <creature>`** walks you to where they are, instead of offering an
  unrelated room that you could say yes to.
- **the play log records `who` typed each line**, and `park` which world it was.

Confirmed and STILL OPEN:
- **the wrong word is still blamed when the fault is the sentence shape.** `let
  X live in Y` works; `let grain bin accept mice` answers "I don't know the word
  'let'". `let` is neither an emote nor a joining word, so the two fixes above
  do not reach it. The general form -- "the first word is fine, the rest is what
  I could not parse" -- is unsolved.
- **`rename <misspelled room>` never suggests a room**, while `go <same typo>`
  does. This sits on documented debt: `raw_phrase_smoke` names `rename` as
  deliberately unconverted, because a room a player NAMED must beat a fuzzy
  creature hit. Read that before touching it.

Explicitly NOT a bug, recorded so nobody re-opens it:
- `purr at <someone>` doing nothing on its own. `teach purr at = pet` makes it
  real affection while the bare `purr` stays a happy noise -- both at once,
  which is what was wanted. **Ask what the keeper meant before building a fix.
  They can teach the game things, and often already have.**
- the seventeen-name ambiguity list. It never lied and never acted on the wrong
  creature: it was correct and unwieldy, which is a different thing from the
  substring fault it got bundled with.

## There is no CHANGELOG

Hearthkin has one; this project does not. Until it does, `git log --oneline
--since=<date>` is the substitute, and this file is the note it should have
been.
