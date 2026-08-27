# Areas — giving the park a shape

> **Who wrote this.** Claude wrote it, for the next Claude, out of a planning
> conversation on 2026-07-28. The keeper made the decisions marked **decided**;
> everything else is Claude's suggestion and is arguable. Being written down
> is not evidence that it is right.

This is piece 3 of [the-next-big-pieces.md](the-next-big-pieces.md)
("Navigation"), answered. That doc recommended pairwise named neighbours and
left two questions open. Both are answered here, and the answer to the second
one changed the design.

---

## What the park actually looks like

Measured from the real park, 2026-07-28:

- **27 rooms. 8 have anything in them.**
- Three more are named but empty: `the sprite fest`, `a house for mice`,
  `the front yard`.
- The other **sixteen are auto-named** — `Indoor 4`, `Outdoor 25`, `Aviary 11`.
  Created, never used, never named.
- **723 creatures live in rooms. 1,557 live in the village.**

Two things follow, and both shaped the design.

**Naming a room is already the signal that it matters.** Every room the keeper
named is either occupied or deliberately set aside. Nothing needs to ask which
rooms are real; the park already says.

**So the authoring cost is eleven lines, not twenty-seven.** That is what made
areas viable rather than a chore.

---

## The decision

**Areas, not pairwise links.** — *decided*

Each room belongs to a named area. Rooms in the same area are near each other.
Every area is reachable from every other.

The rejected alternative was a per-room list of neighbouring rooms. It is more
expressive and it costs more: a list per room instead of one word, every new
room needs adding, and a half-drawn map behaves two different ways — some
rooms would answer with two neighbours and others with all twenty-seven,
depending on whether that room had been got round to yet. An area is one word,
and a room without one is in a single clear state rather than a second
behaviour.

---

## The file

`park_words/areas.txt`, alongside `rooms.txt`, same reader, hand-editable:

```
the glimmer pond = waterside
the owl roost    = the aviaries
the bird house   = the aviaries
mossling forest  = the woodland
the sprite fest  = the woodland
the data center  = indoors
the tribble bin  = indoors
```

Areas are only names. There is nothing to declare and no list of valid areas —
writing a new one on the right-hand side creates it. One area per room; naming
a different one moves the room.

---

## Four rules — *all decided*

**1. Every area reaches every other area.** No area-to-area map. With four or
five areas there is already enough shape, and a second map to draw would buy
very little. If "the woodland doesn't touch the data center" ever matters, it
layers on later.

**2. The village is not on the map.** It holds 1,557 creatures — more than
double everything else combined — and it is a holding pen, not a place you
stand. Always reachable from anywhere, never listed as "nearby".

**3. A room with no area stays reachable.** Listed under something like
"elsewhere in the park". Not hidden, not a problem to be fixed.

**4. `go to <name>` keeps working from anywhere.** This is the rule the whole
feature answers to: **drawing a map must never make a room harder to reach
than it is today.** If a change would, the change is wrong.

---

## What it says

Draft, standing in the owl roost. React to the words — this is the game, not
an implementation detail:

```
You're in the owl roost, in the aviaries.
Nearby: the bird house — 28 creatures. Two empty aviaries here too.
Other areas: waterside, the woodland, indoors.
```

Occupancy ranking and the collapsed-empties line come free; piece 1 already
does both. `where_can_i_go()` already answers a direction word with the full
room list, so most of this is filtering a reply that exists rather than
building one.

---

## Setting an area from inside the game — *decided, the keeper asked for it*

Alt-tabbing to a text editor mid-play is not playing. All three accepted:

```
put the owl roost in the aviaries
the owl roost is in the aviaries
this room is in the aviaries          (from where you're standing)
```

`_resolve_room_name()` in `tff_aliases.py` already turns a typed room
reference into a real room, including the near-miss handling. Reuse it; do not
write a second one.

The phrasing words belong in a word file like every other word, or the vocab
guard will flag them and be right to.

### The rule for writing the file

**Never rewrite `areas.txt` from parsed data.** Read all the lines, replace the
line for that room if there is one, otherwise append. Comments, blank lines,
The keeper's own ordering, and anything the parser did not understand all
survive untouched.

This is the same principle as "keep unknown keys" in the species-text plan, and
it matters more here, because this is a file the keeper writes in too. A
feature that quietly reformats someone's file the first time they use it is
worse than not having the feature.

In shared play, take the existing lock before writing.

---

## Not part of this: solo play can't save a room nickname

Listed as a loose end in `the-next-big-pieces.md`, and it looks like the same
problem. It isn't, and this was got wrong once during the planning conversation
before being checked:

- `handle_remember()` lives in `tff_aliases.py` and is called only from
  `tff_client.py` and `tff_server.py`. `tff_play.py` never calls it. That
  missing call site is the entire bug.
- It writes a **per-player JSON alias store**, not `rooms.txt`. Its own reply
  says so: *"from now on 'the cottage' means Indoor 1, just for you."*

**A nickname is private to one player. An area is park-wide.** Routing
nicknames through `areas.txt`-style shared text would turn one keeper's private
name for a room into everybody's. That is a behaviour change nobody asked for.

The fix is to have solo play call the existing `handle_remember` with a solo
store. Small, unrelated, lands before or after this with no interaction.

---

## Order of work

1. ~~Read `areas.txt`; area membership available to the engine.~~ **done**
2. ~~Filter the `where_can_i_go()` reply to area + other areas.~~ **done —
   and this is the deliberate stop. Play it before step 3.**
3. ~~The in-game `put X in Y` command and the line-preserving writer.~~ **done**
4. ~~Re-run the stuck-log replay (piece 2).~~ **done 2026-08-22 -- and it
   found that the log can no longer be replayed faithfully.** See below.

Steps 1 and 2 are usable without 3 — the file can be hand-edited meanwhile.

### What 1 and 2 landed as

`_load_room_areas()` / `_area_map(state)` in `tff_play.py`, the same shape as
`_load_room_aliases` — the left-hand side is a room reference resolved against
the live rooms at use time, so a line keeps working across a rename. Seeded via
`_seed_all_word_files` like every other word file. The reply is three
announcement keys (`direction_area_room`, `direction_area_unplaced`,
`direction_area_park`), so the wording is editable text like everything else.

Pinned by `dev/areas_smoke.py`. Two of its checks exist because the first draft
got them wrong and only running it showed up:

- **`elsewhere in the park` must be last, never sorted.** Sorted with the real
  area names it landed ahead of `indoors` and read as an area of its own, which
  is exactly what rule 3 says it isn't.
- **A room's count has to be built explicitly.** `tff_engine.pluralize` returns
  the word alone, so the obvious call rendered `the bird house — creatures`.

The first half of that smoke is the load-bearing half: **a park with nothing in
`areas.txt` gets byte-for-byte the old reply.** Most parks will never have an
area, and a feature that changes their reply merely by existing has already
broken rule 4.

### What step 3 landed as

Three phrasings, all working:

```
the owl roost is in the aviaries       (also: belongs in / belongs to / goes in / is part of)
this room is in the aviaries           (also: this one / here / this place)
put the owl roost in the aviaries
```

The joiner words and the "this room" words are in `park_words/area_phrasings.txt`,
sorted longest-first on load so `belongs in` is tried before `is in` could match
inside it — the keeper adds to that file in any order they like.

**The `put` form is the awkward one and is handled separately.** `put` already
belongs to the *move* verb, and a bare ` in ` is far too common to treat as an
area joiner. So the only thing that routes `put X in Y` to the area code is
**X resolving to a real room** — a creature never will, and there is nothing
else you could put a room inside. Anything that doesn't resolve falls straight
through to move with its own messages intact. `put Resident 1 in the bird house`
never reaches the area code at all, and that is pinned.

The writer replaces a room's line if it has one and appends if it doesn't;
comments, blank lines, ordering and unparseable lines all survive. Two bugs
worth not repeating, both found by running it rather than reading it: it
inserted a blank line before each append, which looked tidy for one entry and
had gapped every pair by the fourth — steadily reformatting a file the keeper
writes in, the one thing this function must not do. And a re-set duplicated the
room's line instead of replacing it.

**Not done: a cross-process lock.** The write is a temp-file-and-replace, so a
crash can't leave a half-file, but on a shared park two players setting an area
in the same instant could still have one write win. The park's own lock isn't
reachable from `tff_play`, and inventing a second lock beside it would be worse
than the narrow race it closes. Worth revisiting with gating, since gating is
what makes shared play likely.

---

## Optional gating — areas as places you travel to

*the keeper's, 2026-07-31. **Designed, not built.** The reasoning is here so the
next session doesn't re-litigate it.*

The park is huge, and the reason to give it a shape is not display — it's that
you shouldn't be able to step from any room to any other room as though they
were all one place. So: **you go to the area first, and the park sorts itself
out from there.**

**Two reasons, and the first one was never written down here** (the keeper,
2026-08-22): *"Areas as places I travel to is meant to reduce lag, and also
make the park feel like a place, that, and room descriptions."*

- **Lag.** Not atmosphere — performance. A park where every command can reach
  every room pays for every room. Bounding what's in reach bounds the work.
  This makes gating a **performance** change with a design benefit, rather than
  a design change with a performance cost, and it should be measured that way:
  time a `look` and a bare `care` on a big park, before and after.
- **The park as a place.** Paired explicitly with room descriptions (piece 4 of
  `the-next-big-pieces.md`). They are one thought, not two queue items —
  somewhere you travel to wants something to read when you arrive.

The second half is what makes it worth building. **Players tend their own
areas.** Adding a room you built to your own area is one line, nobody has to
coordinate, and nobody tramples anyone else's work — the shape of the park
becomes the boundary between people's projects, which is a far better fit than
a permissions system nobody wants to administer.

### This contradicts rule 4, and "optional" is the whole resolution

Rule 4 above — *`go to <name>` keeps working from anywhere*, *drawing a map must
never make a room harder to reach than it is today* — is a decided rule, and
gating breaks it head-on. That is not an argument against gating; it is the
reason it must be **off by default and opt-in per park**.

With gating off, everything above is exactly as it is today. With it on, the
keeper has deliberately asked for the constraint, and rule 4 no longer applies
because reaching a distant room in one step is precisely what they turned off.
**Never make gating the default**, and never let a park acquire it by upgrading.

### The shape, as far as it's decided

- **A room in your current area: one step**, as now.
- **A room in another area: go to the area first.** `go to the bird house` from
  the woodland shouldn't refuse and stop — it should say where the bird house is
  and what to do (`the bird house is in the aviaries — go to the aviaries first`).
  A gate that only says "no" is the dead-end shape this project keeps ruling out.
- **A room in no area stays reachable from anywhere.** Rule 3 survives gating
  intact: an unassigned room is not behind a gate, because it isn't anywhere yet.
- **The village stays reachable from everywhere.** Rule 2 already says it isn't
  a place you stand.

### Open, and genuinely open

- **Does `go to <area>` become a real move?** It needs to, for "go there first"
  to mean anything — which means standing *in an area but not in a room* becomes
  a new place to be. That is a new state, and `look` / `leave` / everything that
  asks "where am I" has to answer for it. **This is the bulk of the work**, not
  the gate check.
- **Or does the two-step happen for you?** "The park sorts itself out" could mean
  the game walks you there and says so, rather than asking you to type twice.
  Cheaper, keeps every existing command working, and loses the sense of travel.
  Worth trying the cheap one first and seeing whether it feels like anything.
- **How does an area get an owner?** Nothing in `areas.txt` records a person.
  It could stay social (a convention, no code) — which costs nothing and may be
  entirely enough for a handful of people who talk to each other.
- **Does an owner mean anything enforced?** Recommend not, at first. "Players
  tend their own areas" is already achieved by the map existing; enforcement is
  a separate feature with its own failure modes, and it is easy to add later and
  hard to remove.

### Care at a distance -- ANSWERED by measuring, 2026-08-22

**This section used to describe an open tension. It is stale, and the game
settled it without anyone writing it down.** The keeper said so from memory --
*"Care for everyone hasn't touched or reached out across the park for ages
now"* -- and measured on a scratch park, they are right.

Standing in Indoor 1, with brownies living in BOTH indoor rooms:

| typed | reached |
|---|---|
| `care for everyone in Indoor 2` | nothing -- *"They're not here with you. You'll find them in Indoor 2. Go there, then a plain 'pet' reaches everyone."* |
| `pet all brownie` | the 2 in your room -- *"The others are in Indoor 2 -- go there to reach them."* |
| `pet everywhere` | your room only |
| `refill everything` | your room only |
| `refill water everywhere` | your room only |

So group care is **already scoped to where you are standing**, and it already
does the thing this project keeps asking for: it says where the rest are
instead of refusing. The three ways out listed below do not need choosing --
the game picked the second one (scope to where you are) and softened it with a
signpost.

**What this means for gating: the hard part is gone.** The reason care-at-a-
distance was flagged as blocking is that gating movement while care reached
everywhere would be trivially contradictory. It doesn't, so it isn't.

**How this was measured, because the first two attempts were wrong** -- rule 6
in `CLAUDE.md`, and this is a worked example of it:

- Attempt one snapshotted the park before and after each command and reported
  which rooms changed. Every case came back identical, because an old save's
  first commands do a big catch-up tick and meter decay swamped the signal. It
  was measuring the clock.
- Attempt two used `pet everyone in <other room>` as its positive control --
  and the game REFUSES that, so the control could not tell "the instrument is
  blind" from "the game already does the right thing". The refusal *was* the
  answer, and a less careful run would have read a dead control as a dead park.
- Attempt three's control is: go and stand in the far room, pet, and check the
  detector NAMES that room. It proves the instrument can see a change anywhere
  without assuming any cross-room command works. Signals are affection going UP
  and a meter going UP -- decay only ever goes down, so drift cannot fake either.

The original open question, kept because the reasoning is still the reasoning
if gating is ever built:

### The tension as it was originally written (now historical)

### Gating has to decide about care at a distance, and it is not obvious

Found in real play, 2026-07-31, from the play log: standing in the data center,
`care for everyone in the owl roost` worked; out in the park, `pet all baby AIs`
reached into every room five times over. Meanwhile a bare `pet` scopes to the
room you're standing in.

**None of that is a bug.** `dev/meter_scope_smoke.py` exists precisely to make
"one meter, every room" work from anywhere — five phrasings for it used to
dead-end in a play log, and fixing that was the point. But it means the same
verb has two different reaches depending on whether a group was named, and it is
the clearest example of the park behaving as one flat place.

So gating cannot just be about movement, or it will be trivially contradicted:
you would have to travel to the aviaries to *stand* in the owl roost, while
`care for everyone in the owl roost` still worked from the far side of the park.

The tension is real in both directions. On a 27-room park, cross-room group care
is not a convenience to give up lightly — it is most of how you tend the place
at all. Three ways out, none decided:

- **Gate movement only.** Accept that care reaches anywhere; treat the gate as
  about where *you* are, not where your attention is. Cheapest, keeps every
  existing convenience, and leaves the contradiction sitting in plain sight.
- **Scope groups to your current area when gating is on.** `pet all baby AIs`
  means the ones near you. Coherent, and it makes areas do real work — but it
  silently changes what a command the keeper already relies on does.
- **Ask for the area explicitly.** `pet all baby AIs in the aviaries`, with a
  bare group meaning your current area. More typing, no silent change.

Whichever it is, it should be chosen deliberately rather than falling out of
whatever the gate check happens to intercept.

**Order of work when it's picked up:** the setting, then the "go there first"
message with no gate behind it (a hint is useful even ungated), then the gate,
then standing-in-an-area if it's still wanted. Play after each.

---

## The stuck-log replay, run 2026-08-22 — and what it cost to run

Step 4 above, done. Four faults found and fixed the same day (`expand` losing
the amount, `autobreed` refusing to suggest a room it had just listed, `needs`
not being a word, plus a word file for how you say how many). The details are
in `reading-an-old-play-log.md`, which is where that list lives.

**What matters HERE is the thing that nearly wasted the whole run: the log can
no longer be replayed faithfully, and nothing in the file says so.**

`user_data/server_park.json.play.jsonl` spans 2026-07-17 to 2026-08-20 and
covers **more than one park**. Its last lines (20 Aug, 23:57) are in a park of
one room called `the house` with four cats -- which is exactly what
`server_park.json` is today. But the stuck window worth reading, 15-19 Aug, was
typed into the big park: the gryphon roost, the data center, the snail jail,
the living room. That park is not on disk. The nearest copy,
`server_park_restored.json`, is from 3 August and predates half those rooms.

So replaying that window against the park we have fails on every room name, and
that output reads exactly like a list of parser faults. `reading-an-old-play-log.md`
opens with this warning; **this is the first time it has actually bitten, and
the `park` id that would have caught it landed the day after the log ended**, so
not one of those 7,804 rows carries one. Nor a `who`.

What was done instead, and what to do next time:

- **Read the logged replies.** They are in the file; nothing has to be re-run to
  see them. Fifty distinct stuck commands from 15 Aug on were read by eye. Most
  faults are visible in the reply itself regardless of which park it was --
  `build nook` answering "there's no room type called 'nook'" while listing
  **Chinchilla Nook** is a fault in any park.
- **Then replay only the park-INDEPENDENT ones**, on a park built to have the
  right shapes. Anything about parsing rather than about which rooms exist can
  be reproduced anywhere. All four fixes came from that half.
- **Do not replay the park-dependent ones at all** until a log exists whose
  rows carry a `park` id and the matching save is still around. That is now
  true of every line written since 2026-08-21, so the NEXT replay will be able
  to do what this one could not.

## Played, 2026-08-22 — what the reply should say

This was left open "until it has been played". It had been played, and the
answer had been given more than once without reaching this file. Recorded now
so it stops getting re-asked.

**The wording is fine, and the line count is not a problem.** The keeper:
*"I'd previously said that wording was fine. You can ctrl+up and down arrow to
move around, the lines aren't an issue."* So the questions this section used to
ask — whether `Other areas:` wants its own line, whether the reply runs long —
are **answered: leave them.** A screen-reader user moves by line; more lines is
not more cost. Don't compress this reply to save space, and don't re-open it.

**But it must say WHAT is in a room, not how many.** The keeper: *"you do need to
be told what creatures are in a room, whether it's in an area or not."* This is
the one thing the areas reply gets wrong, and it is the only place in the game
that does:

    where can I go  ->  Nearby: Indoor 2 - 4 creatures.
    rooms           ->  Indoor 2 (indoor) - 4/8: 2 brownies, 2 dogs

`rooms` already names them. The areas reply gives a bare number. It should read
`Indoor 2 — 2 brownies, 2 dogs`, and the "whether it's in an area or not" half
means the same goes for the rooms listed under *elsewhere in the park*.

## Three things found by playing it, 2026-08-22

Found by playing a scratch park by hand rather than by a script. All three are
in the areas feature as shipped.

**1. `go to <an area>` dead-ends.** The reply names areas and then doesn't know
them:

    > where can I go
    Other areas: the orchard and elsewhere in the park.
    > go to the orchard
    There's no room called 'orchard'. Say 'rooms' to hear them...

The park advertising a word it can't hear is the dead-end shape this project
keeps ruling out, and it is worse than an ordinary unknown word because the
game supplied the word itself one line earlier. **This is true today, with no
gating** — it is not blocked on the gating design. The fix may be as small as
`go to <area>` walking you to the best room in that area and saying so.

**2. An area named after a room-type word silently means the type.** The worst
of the three, because there is no refusal anywhere in it:

    > Outdoor 3 is in the meadow      (and Glade 4 is in NO area)
    > go to the meadow
    You step into Glade 4.

`park_words/room_types.txt` line 31 is `meadow = glade`, so "the meadow" was
read as *a glade room* and walked into a room that is in no area at all. Area
names are free text — `meadow`, `pond`, `garden`, `yard`, `aviary` are all
natural things to call an area, and all collide with kind words. The precedence
rule (room name > place > creature > kind word) has no rung for an area.
Whatever the fix, **an area name must not be able to resolve as a kind word
without saying so.**

**3. Concurrent area-building still has no lock, and the keeper agrees it needs
one.** *"We need a way to have two or more people building areas at the same
time not clash, I agree."* The write is temp-file-and-replace, so a crash can't
leave a half-file, but two players setting an area in the same instant can
still have one write win silently. Noted above under step 3 as "not done";
recorded here as **agreed**, not merely observed.
