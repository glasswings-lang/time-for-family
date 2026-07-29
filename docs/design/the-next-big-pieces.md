# The next big pieces

Written 2026-07-28, at the end of a long session, deliberately BEFORE the work
starts — so that the thinking survives a context reset rather than being
re-derived badly. Same purpose as the resume ledger in
`every-word-in-a-file.md`, which exists because that arc died to context
exhaustion once already.

> **If you are a later session picking this up:** read this file, then the
> "Open decisions" section. Two of the pieces below are blocked on a decision
> only Rozaya can make. Don't guess them; ask. Everything else has a
> recommendation with the reasoning attached — disagree if you have better
> information, but say why.

These came out of a real evening of playing, which is why they're worth doing:
each one is something that got in the way, not something that looked untidy
from the inside.

---

## A. Navigation — bounds on what you can see at once

**The problem.** Looking at the park lists everything. With ~2,300 creatures
and a dozen-plus rooms that is a wall, and trimming the text only treats the
symptom. The structural fix is bounds: you should only ever be looking at one
place and what adjoins it.

**Rozaya's own framing:** "Maybe compass wouldn't be so bad after all, at least
then there'd be bounds to what can be looked at at once. Then look all rooms
can be surfaced as a special case with additional vocabulary." Followed by:
"I'm a little uncertain if we should do the compass way or the left/right way,
possibly both. I myself am shit at compass directions."

**Recommendation: named neighbours, not compass and not left/right.**

- Compass needs you to hold an absolute orientation model. She's said plainly
  that's the thing she's worst at.
- Left/right sounds friendlier but is **harder**, not easier: it needs a
  *facing* direction, and the mapping changes every time you turn. That's more
  state to hold, not less.
- Named neighbours need **no orientation model at all**: "From the mouse house
  you can go to: the front yard, the pond." You pick a place. It gives exactly
  the bounds wanted, and `go to <name>` still works from anywhere as a
  shortcut, so nothing gets slower to reach.

**What already exists** (this is a small delta, not a new system):
`where_can_i_go()` already answers a direction word with "there's no compass
here — the park is places with names... you can go to: X, Y, Z". It already
IS the named-exits reply. It just lists *every* room. Giving rooms a
neighbours list and filtering that reply is most of the work.

**Design sketch**
- A room grows a `neighbours` list (room ids). Editable — the obvious home is
  a `park_words/`-style plain file, or a `neighbours` key in the room's own
  data. Prefer the file: it's one place to see the whole map.
- Unset neighbours = connected to the park (today's behaviour), so an existing
  park keeps working untouched and a keeper opts in by drawing the map.
- `look` from inside a room shows the room + its exits. `look all rooms` stays
  as the whole-park scan, with its own words.
- **This resolves backlog item `tff_play.py:_list_target_room_words`** — the
  `list rooms` / `park` collision that's been waiting on a decision. Once
  "the park" is a place you stand in with exits, `park` can mean it
  unambiguously.

**If she later wants compass or left/right flavour**, it layers on top of
neighbours as an optional naming of each link. It must not be load-bearing.

**Open decision:** confirmed? And: are neighbours authored by hand, or derived
from something (build order, room type)? Recommend authored, defaulting to
"connected to the park".

---

## B. Species data as text instead of JSON

**Rozaya:** "The fact that I'm having to catch so many json-spesific errors
makes me sad; I wish that wasn't json. I get that json's easier. text would be
even easier than that, and the game already writes to it."

**She's right, and it's doable.** Nothing about a species needs JSON. It's the
same `key = value` shape every word file already uses, the game already reads
and writes text, and it removes a whole category of error she keeps having to
catch by hand — a stray comma, a missing brace, a smart quote.

**The leverage point:** there is already exactly ONE writer,
`tff_species_author.write_species_files(spec, text_pools)`, and the wx editor
and the text walkthrough both go through it. That invariant is what makes this
tractable. Do not add a second writer.

**Format sketch** (mirrors park_words, so there's one shape to learn):

```
name = Owl
plural = Owls
they grow = slow
litter size = 1 to 2
where they live = aviary, glade
twins = 5%
build recipe = stick 4, leaf 4, moss 2
```

- Lists: comma-separated on one line.
- Durations: already have a plain-language parser (`parse_duration`), so
  `breeding age = 4 hours` works today.
- Percentages: accept `5%` and `0.05` both.
- Unknown keys: keep them, don't drop them — a modder's note shouldn't vanish
  on a round-trip.

**Steps, each landable on its own**
1. A reader for the text format, alongside the JSON reader. JSON still loads.
2. A converter, run once, that writes `<id>.txt` beside each `<id>.json` —
   round-trip verified field-by-field against all shipped species before
   anything is deleted.
3. Point the writer at the text format.
4. Only then, stop reading JSON (or keep reading it forever as a legacy path —
   cheap, and kind to anyone who wrote one).

**Do not skip step 2's verification.** The species spec has ~25 fields and
several are load-bearing for lifecycle timing; a silent conversion error would
show up weeks later as animals ageing wrong.

---

## C. Room descriptions

**Rozaya:** "I looked at the park and got no description of the room, then
realized we could bring rooms to life if we go the text game directionality
rout." And: "If we're gonna do descriptions, we should make them, as usual,
surfaced to a text file. Especially for something like that!"

Straightforward, and it pairs naturally with A — a place you can stand in
wants a description.

- Per room TYPE default, per ROOM override.
- Text pool, same shape as every other pool: one per line, picked at random,
  or a single fixed line if only one is given.
- Room types already have a `description` field; this is about the *place*
  text you read on entering, which is a different thing.

---

## D. Per-species bonding and affection words

**Rozaya:** "We need per-species bonding indicaters; AIs can't shuffle, fish
certainly can't, that needs to be surfaced or editable somewhere."

Right now the closeness words (`park_words/how_close.txt`, added 2026-07-28)
and the "settle in around you" phrasing are park-wide. Each species already
owns its `pet_responses.txt`, so the pattern exists — this extends it to the
bond/mood vocabulary.

- Per-species override file; falls back to the park-wide one when absent.
- **Related gap the guard cannot see:** `_mood_word_for()` returns the literal
  strings `beloved` / `happy` / `content` / `lonely` from an if-chain. Those
  are printed constantly ("a content baby fennec") and are NOT surfaced.
  `dev/vocab_surfacing_smoke.py` only finds words in collection literals, so
  it will never flag them. Worth folding into this piece.

---

## E. Randomise who responds to a pet

**Rozaya:** "affection responses (who responds) needs to be randomized per
pet."

Small. `_pet_reactions_phrase` takes the first two of the cared list for the
blanket summary, so the same animals speak every time. Sample instead.

---

## The last 10 in the vocabulary backlog

`python dev/vocab_surfacing_smoke.py` prints them with reasons. Grouped:

- **Two question shapes** (`_QUESTION_LEAD`, `_CATALOG_QUESTIONS`) — regexes
  with player phrasings baked in ("what can I build?"). These are patterns,
  not lists, so they need a different mechanism than a word file. Possibly a
  file of phrase → command rewrites, which `phrasings.txt` already half is.
- **Four grammar frames** (`_ROOM_QUALIFIERS`, `_KIND_MARKERS`,
  `_LIVING_FRONT`, `_LIVING_MID`) — the scaffolding of "**let** mice **live
  in** X". Moving these changes how sentences are READ, not what things are
  called. Deliberate design work, not a surfacing job.
- **Three parser lists** (`LEADING_NOISE`, `OBJECT_SEPARATORS`,
  `OFF_TARGETS`) — the little joining words. These are what block translation
  outright: nothing works in another language while `the`/`a`/`to` are
  English-only. Highest value of the three groups if translation matters.
- **One waiting on A** (`list rooms` / `park` collision).

---

## Open decisions (ask, don't guess)

1. **Navigation:** named neighbours, as recommended? And authored by hand?
2. **Species text format:** go ahead? (Recommendation: yes, in the four steps
   above, with the round-trip verification not skipped.)

---

## Loose ends worth not losing

- `play_smoke` failed **once**, with `"All the male sprites -- no one to
  move."` where a mouse was expected to move, and did not reproduce in 14+
  runs afterwards. Creature names are randomly sampled, so a name colliding
  with group vocabulary is the likely cause — a known hazard here. Not fixed,
  not forgotten.
- Nothing covers the growth-pace path. A bug was introduced there during this
  session and **every test still passed**; it was caught by checking the
  numbers by hand. Worth a smoke.
- Solo play can't actually save a room nickname — `remember X as Y` is a
  shared-park feature. It now points at `rooms.txt` instead of dead-ending,
  but the asymmetry is still there.
- A British-spelling room name (`data centre` for `the data center`) doesn't
  resolve. `rooms.txt` fixes it without code, but it's a nice example of why
  that file matters.
- Nothing has been pushed. That's Rozaya's call, and always has been.
