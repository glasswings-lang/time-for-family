# The next big pieces

> **Who wrote this, and who it's for.** Claude wrote it, for the next Claude.
> It is not a document the keeper authored, and it should never be handed back to
> them as if it were. They direct the project, makes the decisions, plays the
> game and reports what hurts; the prose, the analysis and every
> recommendation below are Claude's. Where something is theirs it is quoted and
> marked as a quote.
>
> Two consequences, both load-bearing:
>
> - **Don't treat the recommendations as settled just because they're written
>   down.** A previous Claude being confident in Markdown is not evidence. The
>   numbers are evidence; the reasoning is arguable; the opinions are opinions.
> - **The items marked "open decision" are the keeper's to answer.** Writing a
>   recommendation next to one does not pre-answer it, and neither does
>   inheriting this file.

Written 2026-07-28, deliberately BEFORE the work starts, so the thinking
survives a context reset rather than being re-derived badly. Same purpose as
the resume ledger in `every-word-in-a-file.md`, which exists because that arc
died to context exhaustion once already.

**Rewritten the same day.** The first draft ordered this by what looked
structurally interesting from inside the code: navigation first, species-as-
text second. Then the actual play log got read, and the order was wrong. What
follows is ordered by what stops play.

> **Later session picking this up:** read "What the play log says" first. It
> is the evidence for the ordering, and it is more trustworthy than anyone's
> intuition about this codebase, including the intuition in the paragraph
> above. Two pieces are blocked on decisions that aren't a maintainer's to
> make; they're marked. Don't guess them.

---

## What the play log says

`<save>.play.jsonl` records every turn with a `stuck` flag. From a real park:

- **1,494 turns, 97 stuck — a wall roughly every 16 commands.**
- 79 distinct stuck commands.

By kind of refusal:

| count | refusal |
|---|---|
| 29 | "which room did you mean?" |
| 28 | "I couldn't find..." |
| 17 | "there's no..." |
| 16 | "I don't know..." |
| 6 | "I couldn't tell..." |

And the park's shape, which explains the top row:

- **27 rooms, 19 of them empty.**
- `go to <type>` for the commonest indoor type: **11 candidate rooms, 1
  occupied.**
- The commonest outdoor type: **6 candidates, 0 occupied.**
- An aviary type: 4 candidates, 2 occupied.
- 723 creatures live in rooms. **1,557 live in the village** — 68% of the park
  is in one undifferentiated list.

The keeper's own words for why the game goes unplayed: *"It's the wall. It's
the running into bugs wall, largely. It's the thing of, I can't get at rooms
with creatures in them because they're buried behind other empty ones."*

Those are not two complaints. Typing `go to <a kind of room>` and being handed
eleven rooms to choose between, when ten are empty, IS the wall. The parser is
working exactly as designed and the answer is still useless.

---

## 1. Make emptiness count — DONE 2026-07-28

Landed. Occupancy now ranks tied room candidates, and empty rooms are one
footer line instead of a row each. Measured on the recorded stuck log:
**works 27 -> 37, guides-you 38 -> 28**, dead ends unchanged at 17.
On a real park, `edit indoor` went from eleven choices to an answer, and the
room list went from 27 rows to 8 plus one line.

**The single highest-value change available.** It targets 30% of recorded
stuck turns and the keeper's stated reason for not playing, and it needs no
new systems.

An empty room is not an equally good answer to "take me to the aviary". The
game currently treats it as one.

- **Disambiguation:** when a kind-word matches several rooms, prefer the
  occupied ones. One occupied match → just go there. Several → ask, but only
  among those. All empty → say so plainly ("all four aviaries are empty") --
  which is information, not a menu.
- **Listing:** occupied rooms first; empties collapsed to a single tail line
  ("and 19 empty rooms: ..."). Still reachable by name, out of the way.
- **The "which room?" prompt** should say who lives in each option. Choosing
  between names tells you nothing; choosing between "12 cats" and "empty"
  does.

Keep it a display and precedence rule, not a mechanic. Nothing gets deleted,
nothing gets hidden, and naming an empty room directly still works — an empty
room you built on purpose is not a mistake to be corrected.

**Watch out for:** the room-name-beats-type-word precedence (the rule the
whole `every-word-in-a-file` arc was built around). Occupancy ranking sits
BELOW that. A room's own name still wins outright.

---

## 2. Replay the stuck log — RUN 2026-07-28, and re-run after every change

**Change who finds the bugs.** The keeper has been the bug detector, which
means every play session costs one. The distinct stuck commands are already
recorded; none of them need to be hit again to be found.

**First run, 2026-07-28** — 82 distinct commands replayed against current
code: 27 work, 38 guide you, 17 dead ends. After piece 1: **37 work, 28 guide
you, 17 dead.** Re-run it after every change; it is the only measurement in
the project that tracks what playing actually feels like.

The 17 dead ends cluster, and the clusters are the work list:

- **`go to <an animal>`** (4) — `go to dogs`, `go to owls`, and two typo'd
  species names. Naming an animal and expecting to be taken where they live is
  an entirely reasonable thing to type. Nothing supports it.
- **`expand <room> by N`** (5) — a room named after its type doesn't resolve
  in expand, and `expand all` / `expand all <type>` aren't supported at all.
- **Typo'd words inside a GROUP** (5) — `meeters`, `belovid`, `browniesl`.
  Outside a group these get a "did you mean"; inside one the filter reader
  exact-matches and gives up. It needs the same near-match treatment.
- **A name that no longer exists** (2) and one stale room reference.

`CLAUDE.md` already calls this the highest-yield bug-finding loop in the
project. It went unrun for an entire session of bug-fixing, which is the
mistake this entry exists to stop repeating.

Method (from `CLAUDE.md`, worth restating because the classifier is subtle):
replay each distinct stuck command against current code, **each on a fresh
copy of the park**, and sort the reply into works / guides-you / dead end.
**An answerable "did you mean" CONTAINS "I couldn't find"** — a naive
substring check reports working suggestions as failures.

Do this BEFORE picking any more features. It is the cheapest information in
the project.

*(Note: several of the most recent entries in that log — a word for what
you've dug up, a bare `breed`, moving a group from where you're standing —
were fixed on 2026-07-28. Expect the list to be shorter than 79 now. Measure,
don't assume.)*

---

## 3. Navigation — bounds on what you can see at once

Piece 1 taken further, and it should follow rather than lead: it's a bigger
change aimed at the same wall.

**Recommendation: named neighbours. Not compass, not left/right.**

- Compass needs an absolute orientation model. The keeper has said plainly
  that this is the thing they're worst at.
- Left/right sounds friendlier but is **harder**: it needs a *facing*
  direction, and the mapping changes every time you turn. More state to hold,
  not less.
- Named neighbours need **no orientation model at all**: "From here you can go
  to: X, Y." You pick a place. `go to <name>` still works from anywhere, so
  nothing gets further away.

**Most of this already exists.** `where_can_i_go()` already answers a
direction word with "the park is places with names... you can go to: ..." —
it just lists *every* room. Give rooms a neighbours list, filter that reply,
and it's most of the way there.

- Unset neighbours = connected to the park (today's behaviour), so an existing
  park keeps working and a keeper opts in by drawing a map.
- Resolves the last waiting backlog item: the `list rooms` / `park` collision.
- Compass or left/right can layer on later as optional names for each link.
  Must not be load-bearing.

**ANSWERED 2026-07-28 — and the answer changed the design.** The keeper chose
**areas** over pairwise neighbours: one word per room, rooms in an area are near
each other, every area reaches every other. Cheaper to author (eleven real rooms,
not twenty-seven) and it avoids a half-drawn map behaving two ways. They also asked
to be able to set a room's area from inside the game rather than alt-tabbing to an
editor. Full spec, including the four rules and the never-flatten-the-file rule for
in-game writes: [areas-and-neighbours.md](areas-and-neighbours.md).

---

## 4. Room descriptions — WITHDRAWN 2026-08-22

**Superseded by [rooms-that-are-places.md](rooms-that-are-places.md).** The keeper,
asked about it directly: *"My hope was to not tack on room descriptions... it
was to build them from the ability to keep things, to use them to decorate
things, to, eventually, build objects. Right now, rooms are concepts."* A
description written into a field is a label on a concept; what they want is a
description that is what the room's CONTENTS add up to. The second cannot be
reached by improving the first, so this is withdrawn rather than pending.

The original entry, kept because the quote in it is still theirs:

## 4. Room descriptions (as originally written)

*"I looked at the park and got no description of the room, then realized we
could bring rooms to life if we go the text game directionality rout."*

Pairs naturally with 3 — a place you can stand in wants a description. Per
room TYPE default with a per-ROOM override, as a text pool like every other
pool. (Room types have a `description` field already; this is the place-text
you read on entering, which is a different thing.)

---

## 5. Per-species bonding and affection words

*"We need per-species bonding indicaters; AIs can't shuffle, fish certainly
can't."*

The closeness words (`park_words/how_close.txt`) and the "settle in around
you" phrasing are park-wide. Each species already owns its
`pet_responses.txt`, so the pattern exists; this extends it to bond and mood
vocabulary, falling back to the park-wide file when a species says nothing.

**Related gap the guard cannot see:** `_mood_word_for()` returns the literal
strings `beloved` / `happy` / `content` / `lonely` from an if-chain. They're
printed constantly ("a content baby fennec") and are NOT surfaced.
`dev/vocab_surfacing_smoke.py` only finds words inside collection literals, so
it will never flag them. Fold this in here.

---

## 6. Randomise who responds to a pet — DONE 2026-07-28

*"affection responses (who responds) needs to be randomized per pet."*

`_pet_reactions_phrase` took `cared[:2]` -- save order -- for its summary, so
the same two animals spoke after every bulk pet and the rest were permanently
silent. The reaction WORDS were already random, which is why this looked done
from the inside and wasn't from the outside. Sampled now.

Measured on a room of 14 over 40 pets: 2 distinct speakers before, 14 after.

---

## 7. Species data as text instead of JSON

*"The fact that I'm having to catch so many json-spesific errors makes me sad;
I wish that wasn't json."*

Right, and doable — but it helps **authoring**, not **playing**, which is why
it sits here rather than near the top. Nothing above it should wait for it.

**The leverage point:** there is exactly ONE writer,
`tff_species_author.write_species_files()`, and both the wx editor and the text
walkthrough go through it. That invariant makes this tractable. Do not add a
second writer.

Format sketch (mirrors park_words, so there's one shape to learn):

```
name = Owl
they grow = slow
where they live = aviary, glade
twins = 5%
build recipe = stick 4, leaf 4, moss 2
```

Lists comma-separated; durations already parse in plain language
(`parse_duration`); accept `5%` and `0.05` both; **keep unknown keys** rather
than dropping them on a round-trip.

Steps, each landable alone:
1. A text reader alongside the JSON reader. JSON still loads.
2. A converter writing `<id>.txt` beside each `<id>.json`, **round-trip
   verified field-by-field against every shipped species** before anything is
   deleted.
3. Point the writer at text.
4. Only then stop reading JSON — or keep the legacy path forever; it's cheap.

**Do not skip step 2's verification.** Several of the ~25 fields are
load-bearing for lifecycle timing, and a silent conversion error would surface
weeks later as animals ageing wrong.

---

## The last 10 in the vocabulary backlog

`python dev/vocab_surfacing_smoke.py` prints them with reasons. Grouped:

- **Two question shapes** — regexes with player phrasings baked in. Patterns,
  not lists; they need a different mechanism than a word file. `phrasings.txt`
  is already half of one.
- **Four grammar frames** — the scaffolding of "**let** mice **live in** X".
  Moving these changes how sentences are READ, not what things are called.
  Design work, not surfacing.
- **Three parser lists** (`LEADING_NOISE`, `OBJECT_SEPARATORS`,
  `OFF_TARGETS`) — the little joining words. These are what block translation
  outright: nothing works in another language while `the`/`a`/`to` are
  English-only. Highest value here if translation ever matters.
- **One waiting on piece 3** (the `list rooms` / `park` collision).

---

## Open decisions (ask, don't guess)

1. ~~**Navigation:** named neighbours, as recommended? Authored by hand?~~
   **Answered** — areas, not neighbours. See
   [areas-and-neighbours.md](areas-and-neighbours.md).
2. **Species text format:** go ahead, in the four steps above?  *(still open)*
3. **The growth question below has still not been put to them.**  *(still open)*

---

## The question underneath all of this

68% of the park lives in the village, and the park only ever grows: cozy
design, no death, breeding, no cap, and no way to let an animal go that isn't
emigration. Every creature is one more small obligation, and `CLAUDE.md`
already warns against pushing the keeper toward completionism. No button does
that. **The park itself does it now.**

Pieces 1 and 3 make the wall smaller. Neither makes it shorter. Whether the
park should have a natural size — or a kind way to let animals go, or
auto-breed off by default with a gentle "your rooms are full" — is a real
design question that has not been asked yet. **It is the keeper's to answer,
not a maintainer's to decide.** Recorded here so it doesn't get lost.

---

## Loose ends worth not losing

- `play_smoke` failed **once** with a group-scoping mismatch and did not
  reproduce in 14+ runs afterwards. Creature names are randomly sampled, so a
  name colliding with group vocabulary is the likely cause — a known hazard
  here. Not fixed, not forgotten.
- **The growth-pace path had no cover.** A bug was introduced there once and
  every test still passed; it was caught by checking the numbers by hand.
  Partly answered since: `dev/age_in_your_hours_smoke.py` drives real paces
  and asserts what an age PRINTS as, and `dev/settings_smoke.py` asserts the
  dial lands on the save. **Not verified: the maturation maths itself** — that
  a pace change moves when a creature actually grows up, rather than only how
  its age reads. Check before trusting this line either way.
- ~~Solo play can't save a room nickname.~~ **FIXED, and this note was stale
  for weeks after it was.** The missing call site diagnosed on 2026-07-28 now
  exists: `tff_play_going._room_nicknames_around()` does all three halves for
  a solo turn (store a `remember`, rewrite your names in, rewrite them back
  out), and the server passes `aliases=False` so it stays out of the way.
  Covered by `dev/solo_hears_it_smoke.py`, under "your own name for a room,
  with no server anywhere": remember it, walk to it by that name, list what
  you taught. Still true and still worth keeping: a nickname is private to one
  player and lives in a JSON store, an area is park-wide and lives in
  `rooms.txt` — they must not be merged.
  **Checked 2026-09-02 by a session that came here looking for the easiest
  open job and found it already done.**
- An alternative spelling of a room name doesn't resolve. `rooms.txt` fixes it
  without code, which is a good example of why that file exists.
- **`phrasings.txt` has TWO readers and TWO shipped lists (found 2026-08-31).**
  The keeper spotted the smell unprompted -- *"how come tff phrases exists?
  didn't we not wanna tie anything up in there in case we had to change it
  later?"* -- and the answer is that the READER belongs in code; the wrinkle is
  that there are two of them:

  | | reads | matches | knows slots? |
  |---|---|---|---|
  | `tff_phrases.load` / `rewrite` | `phrasings.txt` | the WHOLE line | yes, and checks them |
  | `tff_play._load_phrasing_rewrites` | `phrasings.txt` | the FRONT of a line | no -- `<creature>` is a literal |

  Two seed lists too: `tff_phrases.SHIPPED_RULES` and
  `tff_play_core.shipped_phrasings()`, with different syntaxes (`<slot>` vs
  `[a|b]` alternation). Both end up as lines in the same file.

  `_load_phrasing_rewrites` runs FIRST, inside `_normalize_input`, before
  `_phrase_rewrite` ever sees the line. **So a short literal rule silently eats
  the head of a longer sentence.** Adding `how is everyone = look` turned
  `how is everyone doing` into `look doing`; the park then answered *"I couldn't
  tell what 'doing' means. Did you mean dog?"* -- a worse reply than the refusal
  it replaced. Caught only by `dev/recorded_session_smoke.py`, which had that
  exact sentence in its 87 turns. None of the other 119 smokes noticed.

  **The sharp edge is now guarded (same day).**
  `tff_play._whole_line_phrasings()` keeps the prefix pass off any line that is
  itself a whole rule, so the whole-line reader receives it intact. It is a
  list of lines to leave alone, deliberately NOT a third parser. Held by
  `dev/whole_sentence_phrasing_smoke.py`, which also pins the thing the fix
  could have broken -- a one-word rule must still rewrite the head of a longer
  command -- and which was verified failing on the pre-fix code (it produced
  the 'dog' line).

  **The duplication itself is untouched. The real fix is still one reader.**
  To be precise about the precedent, because the first draft of this note
  overstated it: `tff_rules` is titled "one reader for every rule file" but its
  remit is the BLOCK-shaped files (`needs.txt`, `family.txt`), and
  `phrasings.txt` is a `key = value` park_words file, outside it. So this is not
  a broken promise -- it is the same PRINCIPLE ("stop the same parser being
  written a third time") not yet applied to a second family of files. Not
  attempted here: the prefix reader also carries the `[a|b]` marker
  syntax and the `_force_movement` pinning of the going-words, so merging them
  is a real piece of work rather than a deletion. **Anyone adding a phrasing
  before that lands: keep the left-hand side a whole sentence, or check it
  against a longer sentence that starts with the same words.**
- Nothing has been pushed. That has always been the keeper's call.

---

## Not seeing a thing at all, as distinct from not hearing it (2026-08-13)

`mute` (landed 2026-08-13) quiets three kinds of noise: the chimes, the park
talking to itself, and what other keepers do. It is deliberately about NOISE.
A muted feed still writes everything into the transcript, because dropping
something silently is the failure this park is built to not have.

**The keeper wants the other one too, and it is a separate feature:** being able to
stop another keeper's moves -- more generally, another PLAYER's moves --
appearing in your feed at all. Same for ambient announcements. Not "don't say
it", but "don't show it to me".

Three reasons it is not just another row in `MUTABLE`:

1. Muting is about how a thing reaches you. This is about whether it reaches
   you. A muted feed is still *there* to scroll back through; a filtered one is
   not, and that difference has to be a deliberate choice rather than a side
   effect of a switch that sounds similar.
2. **A blanket switch comes FIRST; per-player is a refinement on top of it, and
   must never be the only route.** "Quiet one kin but not another" is a useful
   thing to be able to say, but if hiding six players means six separate acts
   then it is not a feature, it is a chore -- and it is the same barrier as
   drawing an automation envelope one point at a time: the work is in the
   assembling, not the reaching. The keeper, on the first draft of this note:
   *"It's not gonna be scalable per player... if that's going to exist like
   that, then we need a global mute. Or a way of turning off all that."*
   So: `hide others` as one act, first, and naming an individual only ever as
   a narrowing of it. The noise half already works this way -- `mute others`
   is one switch for everybody -- and the showing half should match.
3. Anything hidden needs a way to find out it was hidden -- a count, a way to
   ask "what did I miss" -- or it becomes exactly the silent drop above.

**Explicitly deferred until the hardcoding is done** (see
`words-still-trapped-in-code.md`). Their call: the words being reachable comes
first.

---

## When two keepers want the same creature in different rooms (2026-08-13)

Raised while writing the note above. In a shared park people will move the same
animal back and forth -- the keeper: *"you know damn well people are gonna be
yanking creatures back and forth... which... ugh"*.

**Per-player muting does not solve this.** It stops you watching the
tug-of-war; the creature is still being dragged. Worth being clear about,
because the two features sit next to each other and it would be easy to ship
the mute and think the problem is handled.

**The obvious answers are all the wrong shape for this park.** Ownership,
locks, permissions, "you can't touch mine" -- every one of them is a rules
system with a punishment in it, in a game whose whole premise is that nothing
punishes you. A permission error is a told-off.

**The shape that fits: the creature gets a say.** The park already tracks how
well an animal knows a keeper and how settled it is. So a creature who is
beloved of someone and comfortable where it is does not simply teleport on a
whim -- it takes a while to settle, or it wants to go home, or it plainly reads
as unsettled: *"Cinders has been moved four times today and is out of sorts."*

That turns a fight over property into something the animals FEEL. Nobody is
told off, no move is refused, the cat is just miserable -- and everyone can see
it. The consequence is care, which is the only currency this game has.

Open questions, none of them decided:

- Does a move ever actually fail, or only ever cost? (Leaning: only ever cost.
  A refusal is a rule; unhappiness is a consequence.)
- Does the creature's own bond decide, or the room's? A creature bonded to a
  PERSON and a creature settled in a PLACE are different feelings.
- How long is "settled"? Long enough to notice, short enough not to punish
  ordinary tidying.

**Missing regardless of any of the above: a trail.** Nothing records who last
moved a creature, or when -- `grep` finds no `moved_by` / `last_moved` anywhere.
Without it you cannot tell a disagreement from someone tidying up, and neither
can the game. That much is worth having even if none of the rest is ever built.

Much easier to get right before there are six people in the park than after.

---

## SETTLED 2026-09-02: the hosted heartbeat IS ticking

The section that stood here was an open, unconfirmed worry that a hosted
park might not be living between commands — which, if true, would have
meant aging, meters, needs, pairing, friendships, the den and auto-breeding
were all silently frozen on every shared park. It was right to write it
down and right not to conclude it. It is now answered: **it ticks.**

HOW IT WAS CHECKED, because the method is the point. The old note proposed
watching `/feed` twice, 15 seconds apart, with nobody typing. That test was
run — the count sat at 27 both times — **and it proves nothing.** The feed
only grows when the park has something to SAY, so a quiet park and a dead
one look exactly alike through it. It is the lonely-absence trap this
project holds a ratchet at zero for, in a design note rather than a smoke.

What answers it is a POSITIVE reading of the world moving: the heartbeat
writes the save every beat, so `state["last_tick"]` must advance on its own.
Read straight off `user_data/server_park.json` (no command typed, nothing
imported, so no catch-up pass could have done the work instead):

    last_tick        1788383398.6
    15 seconds later 1788383413.6      -> moved by 15.0 seconds

So the world advances with nobody at the keyboard. The earlier failure was
an artifact of that one launch — backgrounded through an agent's sandboxed
shell with output redirected, which had already swallowed the startup print
lines. Note this park was ALSO started from automation (a detached hidden
process), and ticked regardless, so the fault was narrower than "started by
a tool" — it was that particular shell.

The general lesson is worth more than the answer: **"nothing appeared" is
not a reading.** Ask the world for a number that must change, and watch it
change.
