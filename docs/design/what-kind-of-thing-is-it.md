# What kind of thing is it

The map that `files-all-the-way-down.md` was archived waiting for.

> **Who wrote this, and who it's for.** Claude wrote it, on 2026-09-06, at
> Sage's request. The goal and the principle it's measured against are Sage's
> and are quoted. The sorting, the findings and the recommendations are mine,
> and a recommendation written down confidently is still just a
> recommendation. Nothing here is built.

The goal, in Sage's words:

> "Ideally the code measures. That's it. Numbers can be however. They're still
> absolute at the end of the day, insofar as Python's concerned."

And the constraint that came with it, which changes the design of the
condition language:

> "'And' is too a connecting, specifying word. It lives *in* Python."

That is right, and it dissolves the thing that stopped the object engine. The
gap was never that a file couldn't say "and". It was the assumption that the
keeper would have to write it. A `when` should be a **list of plain
statements**, all of which must hold. The joining is the engine's job, in the
same place every other connecting word already lives. No boolean expressions
in a content file, ever.

---

## Why a map first

The archive note on `files-all-the-way-down.md` says the pieces of TFF have
never been sorted by what kind of thing each one is, and that building an
object engine on an unmapped world was building on sand.

That was correct, and this is the sand made into ground. Everything below was
read out of `tff_engine.py`, `tff_rules.py` and the type files, not
remembered.

---

## The six kinds of thing the park is made of

### 1. A measure — a number with a direction, a speed, and named rungs

This is the biggest finding, so it goes first: **the park has six of these and
treats them as six different features.**

| | value | moves | rate comes from |
|---|---|---|---|
| a room's meters | 0–1 | down | the room type's `decay_seconds`, scaled by who lives there |
| a need that runs out | 0–1 | down | the species' `needs.txt` (`runs out after: 12 hours`) |
| a need you teach | 0–1 | up only | nothing — it only moves when you do it |
| affection | 0–1 | down | `affection_decay_seconds`, a park dial |
| a bond, per keeper | 0–1 | up only, permanent | acts: `BOND_PER_GIFT`, `BOND_PER_CARE` |
| age | seconds | up only | the clock |

Every one of them is: a value, a direction, a speed (possibly *never*), and a
ladder of named rungs. `LADDERS` in `tff_engine.py` already holds five of the
six ladders in one table, with the floors editable from
`park_words/how_much.txt` and `how_close.txt`. **That table is the proof the
unification is real** — it was built because three places had written `0.9`
separately and nothing checked they agreed.

Two things are still outside it:

- **Age.** Its rungs (baby / adult / elder) are thresholds in *seconds* from
  the species spec, not floors on a 0–1 ladder. Same shape, different scale.
  It is the only measure that never saturates.
- **Room meters** are in `LADDERS`, but a meter's *identity* (which meters a
  room has at all) comes from the room type JSON, while a need's identity
  comes from a per-species text file. Two files, two formats, one idea.

**What this means for a `when`.** If the engine gets one idea of a measure,
then `sunning is empty`, `the pond's water is low` and `you are beloved to
them` stop being three different checks and become one, and every measure
added later is askable for free. **This is the single highest-value thing in
the map.**

### 2. A thing that is somewhere

Four ways an item can exist, and only two of them are the same shape:

- **In your pockets** — `state["inventory"]`, four sections (common,
  uncommon, objects, treasures). A *count*, not a record. Sticks and moss are
  spent on building; objects and treasures are the giftable ones.
- **Given to a creature** — `cat["gifts"]`, a list of records:
  `{item, from, at, description}`. Permanent, never decays.
- **Kept in a room** — `room["things"]`, a list of records:
  `{item, from, at, description, section}`, optionally `{relation, holder,
  as_typed}` for where it sits.
- **Dissolved into a room** — build and expand recipes take materials and
  turn them into an integer. The park has no memory of what you made.

**Findings.**

`give_item` and `keep_item` are near-identical functions writing near-
identical records. That duplication is the same "special case instead of one
general rule" shape the object engine exists to kill, one floor down.

**Nothing anywhere holds state on an individual item.** This is the precise
gap under the laser pointer. The proof-of-concept's `set on` / `clear on` need
somewhere to live, and there is nowhere. The good news is that it is *small*:
a kept thing is already a dict with fields on it, so a `state` field on that
record is a one-line addition, not a subsystem. A pointer that is on is a
record with a flag set.

The harder half is that an item in your pockets is a bare count, so a laser
pointer you have not put down anywhere has nowhere to be on. **That was put to
Sage as a design question and the answer came back that the question was
wrong** — see the open questions below. A pointer in your pocket can be on;
the count is a fact about a dict, not about the world. What the pockets
actually need is the rule a stack always meant: **things stack while they are
identical, and a thing that has become different stands on its own.**

### 3. A place

- **A room** — has a type, meters, a slot count, creatures, things, a name.
- **The village** — `state["village"]`, a list. A renameable name on the
  state. No type, no meters, no slots, no things.
- **The den** — `state["den"]`, the same again.

**Finding.** Two of the three places in the park are not rooms, so anything
written for rooms has to be written a second time for them, or silently not
work there. This is already visible in the engine: the settling check consults
who else is in the room, and the village branch skips it with a comment
explaining that the village has no room. A condition language that can say
`where: a room` will need an honest answer for the other two.

### 4. A relationship between two creatures

Partner, friend, parent, child, sibling, close to — from
`park_words/family.txt`, with each relation saying which family circle it
draws each side into.

**This one is already right, and it is the model.** The relations are named in
a file, the rule for what a relation *does* is code, and adding a relation
does not need Python. When the condition language needs a shape to copy for
"who is here with them", copy this.

### 5. A mark that says this already happened

`elder_announced`, `retired_announced`, `settled`, `no_room_warned` — plain
booleans stamped on a creature so a one-shot event fires once.

**Finding.** This is exactly what a moment's "don't say this again" needs, and
right now it is hand-rolled per event, with a different field name each time.
One general version of this is what lets the engine handle repetition on the
keeper's behalf instead of asking them to think about it.

### 6. A rule number

Thresholds, rates, costs, chances. Three homes:

- **park dials** — `state["settings"]`, editable through `settings.txt`
- **type files** — species and room-type JSON, editable
- **Python constants** — `BOND_PER_GIFT`, `BOND_PER_CARE`,
  `SETTLED_AFFECTION`

**Finding.** The third list is small, but it is the same *kind* of number as
the ladder floors, which are editable. Two numbers that mean the same sort of
thing, one reachable and one not, is the failure shape this project keeps
undoing.

---

## And the seventh thing, which is the whole problem

**What the park does on its own.** Every tick it runs a series of passes:
decay, auto-breeding, expecting, life stages, elder production, emigration,
homecoming, settling. Each one is bespoke Python that knows how to look at
the world and decide something.

That is where every "when this, then that" in the game currently lives, and
none of it is reachable. The object engine, the moments file, and this list
are all the same request: **one general pass that reads its whens from files,
so that adding a new one is writing, not coding.**

---

## What I'd build, and the order

1. **One idea of a measure.** Fold the six into one shape — value, direction,
   rate, ladder — so a condition can ask about any of them the same way. Age
   joins as a measure whose ladder is in seconds. This is the foundation and
   nothing else is worth doing first.
2. **One idea of a thing that is somewhere**, with a `state` field on it.
   Merge the gift and kept-thing records. This is what makes the laser
   pointer possible.
3. **One idea of a mark**, replacing the hand-rolled `*_announced` booleans,
   so repetition is the engine's business.
4. **Then the condition language**, against those three. A `when` is a list of
   statements. Each statement names a measure at a rung, a place, a relation,
   a thing being present, or a mark. Nothing else. No "and", no expressions,
   no nesting.
5. **Then the general pass** that reads whens and says whats — and the
   ambient lines, the away report and the moments idea all become content in
   it, which is how the feature pays for itself by deleting code.

Steps 1–3 are refactors with no player-visible change, which means each one
can be proved by the recorded session coming back byte-identical. That is a
real safety net and it is the reason to take them in this order.

---

## Open, and genuinely the keeper's

- ~~**Can an item be on or off while it's in your pockets?**~~ **ANSWERED by
  Sage, 2026-09-07, and the answer corrects the question.** Yes, obviously:

  > "you can turn lazer pointers on in your pockets, and play with them, and
  > plus, some stuff can be carried and some can't, or some stuff can be
  > carried a little and some can only be carried not at all so being in a
  > place doesn't stop nothin. you can hide a lazer pointer in your pocket
  > just fine and have it still be on."

  The question was wrong, and it was wrong in the way this whole document
  exists to catch: **it let the STORAGE shape decide what a thing is allowed
  to be.** Pockets are a bare count today, so "a carried thing cannot have a
  state" got mistaken for a fact about the world instead of a fact about a
  dict. Being somewhere does not stop anything.

  Two consequences, and neither is a new mechanism:

  1. **Stacking is for things that are identical.** Six pebbles are
     interchangeable and a count is the right shape for them. The moment a
     thing is different from its neighbours -- it is on, it is brass -- it
     stops being interchangeable and stands on its own as a record. That is
     not a special case for pockets; it is what a stack always meant.
  2. **How carriable a thing is, is a DIAL ON THE THING** -- fully, awkwardly,
     not at all -- and so it goes in the object's own file with everything
     else about it. Not a rule about places. Places do not own it.

  And the reason it matters, which is the part worth not flattening: a pointer
  that is on **in your pocket** can still make noises and throw light on the
  walls, *"and those could be critters."* An object's effect reaching out and
  making something is downstream of everything here -- do not design it yet --
  but it is the direction, and a model where a thing has to be set down before
  it can do anything would have quietly ruled it out.
- ~~**Should a `when` ever change anything, or only ever speak?**~~
  **ANSWERED by Sage, 2026-09-07: yes, it can change things, and the engine
  has no opinion about it.**

  The question had been put as a safety trade-off — speaking-only is safe by
  construction, changing is where punishment could sneak in — and a limit was
  proposed on the mechanism itself (a moment may move a mood and nothing
  else). Sage rejected the framing, and was right:

  > "opening the door to punishment is something to worry about on the design
  > side; the game itself, the engin, is neutral there"

  **Cozy-by-default is a DESIGN value, enforced in the content and in the
  conversation about it — not a restriction welded into Python.** An engine
  that refuses to let a rule change a mood is not neutral; it is one with an
  opinion baked in, and it is the keeper's opinion to hold, not a
  maintainer's to hard-code. Worse, welding it in is self-defeating for this
  whole arc: a value judgement in code is exactly the kind of thing that
  later needs a coder to revisit, which is the dependency all of this exists
  to remove. Same rule as "the code measures, that's it", one floor up.

  **What the engine DOES still refuse is a separate category, and it is not
  about values.** A rule that triggers a rule that re-triggers the first and
  never stops. A change that leaves a park unsaveable. A rule that fires hot
  enough to flood the screen reader. Those are "this would eat your park",
  and they are equally true of a rule that made every creature happier. The
  engine refuses what would BREAK. It has no view on what is KIND.
- **What can a condition see?** Every name a `when` may use is a promise that
  name keeps existing. Be generous now and conservative later; adding a name
  is easy, discovering a missing one when no Claude is available is the whole
  fear this work exists to answer.

---

## The warning worth carrying

The reason to do the measures first is not tidiness. It is that a condition
language built on six separate features will grow six separate condition
kinds, and the seventh measure anyone adds will need Python to be askable.
That is the same trap as the missing "and", one floor up, and it would be
much harder to see from inside.
