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

## What was actually confirmed on 2026-08-21

Fixed:
- a creature's name matching inside an ordinary word (`look meaters` → an AI
  called Ter; `refill meaters` *petting* him and reporting success). Three
  places had it.
- ambiguity now always asks, reading out at most three and stating the count.

Confirmed and NOT fixed:
- the game blames the wrong word: `purr` works, `purr at Piper` says it does not
  know "purr"; `let X live in Y` works, `let grain bin accept mice` says it does
  not know "let". In both, the real problem is the rest of the sentence.
- `rename <misspelled room>` never suggests a room; `go <same typo>` does.
- `go to <creature>` suggests an unrelated room, while `where is <creature>`
  knows exactly where they are.
- `needs`, `areas`, `sanctuary` are unknown words. Those are files, not code.

Explicitly NOT a bug, recorded so nobody re-opens it:
- `purr at <someone>` doing nothing. `teach purr at = pet` makes it real
  affection while the bare `purr` stays a happy noise. Both, at once, which is
  what was wanted. **Ask what the keeper meant before building a fix — they can
  teach the game things, and often already have.**

## There is no CHANGELOG

Hearthkin has one; this project does not. Until it does, `git log --oneline
--since=<date>` is the substitute, and this file is the note it should have
been.
