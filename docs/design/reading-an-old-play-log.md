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

## The instruments were wrong more often than the game was

Worth stating on its own, because it was the shape of the whole session. Every
one of these was caught by running against the old code or by one of the
project's own ratchets. None was caught by being careful:

- a reply-classifier scored the worst bug in the park as WORKING, because a
  confident description of the wrong animal contains no refusal words;
- a sweep script counted a timed-out smoke as a pass, and missed two of the
  suite's own failure formats;
- a `grep -c` for failures returned 0 against a run that had two;
- seventeen new checks asserted only an absence, so they were equally true of
  silence -- written by somebody who had already caught four of those the same
  evening and was writing commit messages about it;
- a reading was taken off a server started before the code it was testing --
  the trap this very file tells you to check for;
- and a timing test went red because the machine was busy, which is a real
  answer to a question nobody asked.

The rule that comes out of it is rule 6 in `CLAUDE.md`: **prove the instrument
can fail before you believe it passed.** Feed it something broken. A checker
that has never been seen to report a failure is not a checker.

## This log cannot be replayed faithfully any more (2026-08-22)

The trap at the top of this file, sprung for real the first time anyone tried.

The log spans **more than one park**. Its last lines (20 Aug, 23:57) are in a
park of one room called `the house` with four cats -- which is what
`server_park.json` is today. The stuck window worth reading, 15-19 Aug, was
typed into the big park: the gryphon roost, the data center, the snail jail.
**That park is not on disk.** `server_park_restored.json` is from 3 August and
predates half those rooms.

So: replaying 15-19 Aug against today's park fails on every room name, and that
output reads exactly like parser faults. The `park` id that would have caught
this landed on 2026-08-21, the day after this log ended -- **not one of its
7,804 rows carries one, or a `who`.**

What worked instead, and it is the method to reach for whenever the park is
gone or unknown:

1. **Read the logged replies.** They are already in the file. Fifty distinct
   stuck commands from 15 Aug on, read by eye. Most faults show in the reply
   whatever park it was: `build nook` -> "there's no room type called 'nook'"
   while listing **Chinchilla Nook** is wrong in any park.
2. **Replay only the park-INDEPENDENT ones**, on a park built to have the right
   shapes. Anything about parsing rather than about which rooms exist
   reproduces anywhere. All four of this run's fixes came from that half.
3. **Leave the park-dependent ones alone** until a log exists whose rows carry
   a `park` and the matching save survives. True of everything written since
   2026-08-21, so the next replay can do what this one could not.

One more instrument failure, added to the tally below because it is the same
shape: the first attempt at reading this log counted `stuck` by truthiness
after stringifying it, so `'False'` -- a non-empty string -- would have counted
as stuck. It happened to be a real bool and the number came out right, which is
the worst kind of near miss: correct answer, broken method, nothing to notice.

## Attribution, until the log carries `who`

`<save>.feed.jsonl` records `who` and the command text (as `> command`), with no
timestamp. Match on the command text to find out whose turn it was. Clumsy, and
the real fix is a `who` field on the log itself — same shape as the `park` fix,
not yet done.

## What was confirmed, and what happened to it

**Kept current on purpose.** This file's whole argument is that a stale list
reads as a bug list, so leaving my own stale list at the bottom of it would be
a poor joke. If you fix one of these, move it up.

Fixed 2026-08-22, by the replay this file exists to make safe:
- **`expand <room> by 7 by treasure` added ONE slot and said so cheerfully.**
  No refusal in it anywhere, so `stuck` never marked it -- it is in the log
  twice as a turn that looked fine. 'by' is the amount word and so was
  deliberately not a paying word; 'by treasure' therefore matched nothing, the
  trailing-number peel wanted digits at the end and found "treasure" there, and
  the room matcher is forgiving enough to spot the room inside the junk. Room
  found, amount lost, default of 1 used. The comment above that code describes
  the SAME fault being fixed once before for 'with treasure'.
- **how you say how many is a word file now** (`park_words/amounts.txt`,
  `by = add` / `to = total`). Moss's call, and it turned up a second
  hard-coded copy of those two words in the dispatcher -- so a word added to
  the file would have worked in one phrasing and silently not in the other.
  Worth knowing: `vocab_surfacing_smoke` could not have found either. It reads
  lists at the top of a file or in a class body, and inline lists of three or
  more. That pair was two words inside a function -- through both holes.
- **`autobreed sky` asks now.** It said "There's no room called 'sky'" and then
  listed "the night sky" in the same sentence. The one verb that dead-ended
  where go / move / expand / care all offer you the room.
- **`needs` is a word.** Needs shipped 2026-08-19 and work; `look <creature>`
  prints them. Only the ASKING was missing, and `needs` was the last line in
  this log. Bare `needs` gives what is running low where you stand; `needs
  <animal>` or `<name>` gives it in full.

Confirmed NOT a fault, checked rather than assumed:
- `build aviar` does redirect. It was reported as a dead end off one reading
  taken while standing INSIDE a room, which is a different path. Moss said
  it had redirected her in real play; she was right.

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
