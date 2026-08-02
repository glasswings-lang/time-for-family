# Areas — giving the park a shape

> **Who wrote this.** Claude wrote it, for the next Claude, out of a planning
> conversation on 2026-07-28. Rozaya made the decisions marked **decided**;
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

## Setting an area from inside the game — *decided, Rozaya asked for it*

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
the keeper's own ordering, and anything the parser did not understand all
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
4. Re-run the stuck-log replay (piece 2). It is the only measurement that
   tracks what playing feels like, and it went unrun for a whole session once.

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

*Rozaya's, 2026-07-31. **Designed, not built.** The reasoning is here so the
next session doesn't re-litigate it.*

The park is huge, and the reason to give it a shape is not display — it's that
you shouldn't be able to step from any room to any other room as though they
were all one place. So: **you go to the area first, and the park sorts itself
out from there.**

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

Still unwritten, and deliberately so until this has been played: the reply's
shape past "does it read right" — whether `Nearby:` wants the counts at all,
whether `Other areas:` wants to be its own line, whether an area with one room
in it should say anything. Those are reactions to hearing it, not decisions to
make in advance.
