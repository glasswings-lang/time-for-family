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
3. The in-game `put X in Y` command and the line-preserving writer.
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

Still unwritten, and deliberately so until this has been played: the reply's
shape past "does it read right" — whether `Nearby:` wants the counts at all,
whether `Other areas:` wants to be its own line, whether an area with one room
in it should say anything. Those are reactions to hearing it, not decisions to
make in advance.
