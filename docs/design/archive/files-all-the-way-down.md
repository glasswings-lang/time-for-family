# Files all the way down

> **ARCHIVED 2026-09-01, same night it was written. Read this box before
> anything else on this page.** This is not the current plan, and nothing in
> it should be built on or extended as-is. Late the same night, the keeper
> caught two real problems with going straight from this doc to more spec:
> tacking object-by-object detail onto an existing shape repeats the exact
> "special case instead of one general rule" trap this whole idea exists to
> avoid (found trying to write a garden object: the condition language here
> can't say "and," so a second object would have needed Python just to
> combine two checks) -- and more fundamentally, TFF's actual pieces (meters,
> needs, objects, slots, time, breeding) have never been sorted by what kind
> of thing each one IS. Building objects into a world whose own shape hasn't
> been mapped yet was building on sand. **The next step is that map, done
> deliberately before any more spec gets written -- not a return to this
> document.**
>
> **The map was written on 2026-09-06: `../what-kind-of-thing-is-it.md`.** Read it before
> resuming this. It also settles the "and" problem -- a `when` is a LIST of
> statements, and the joining stays in Python, which is Sage's own rule. Kept here, not deleted, because the five-word engine idea and
> the reasoning behind it are still probably right; what was premature was
> proceeding straight to content on top of it.

> **Who wrote this, and who it's for.** Claude wrote it, for the next Claude,
> out of a conversation on 2026-09-01 with Sage and the keeper. The design and
> the reason it matters are theirs and are quoted directly. **Nothing here is
> built.** This supersedes the per-item "give a toy a verb" framing earlier in
> the same conversation — that was a smaller, weaker version of this.

---

## The idea, in Sage's words

> "An object has conditions that are layed out entirely by the file. Play with
> cinders with laser pointer (and friends) when the pointer's not on gets,
> 'Looks like you haven't turned it on.' The turning it on condition isn't in
> code. It's in its file. So, eventually, is the fact that you can upgrade it to
> `<arbitrary type>` for `<however many things you dig in the park for>`, which
> changes its conditions to `<whatever>`. Files. Files all the way down."

Not "each interactive item gets a Python hook." One general engine reads an
object's file, sees what state it's in, checks whether the verb you typed is
allowed in that state, and says what the file says to say. A laser pointer
that's off isn't special-cased anywhere — it's an object whose file says a
condition isn't met, using the same mechanism every other object uses.

Upgrading is not a new mechanism either. It's the same engine: a verb (`upgrade
the laser pointer`), gated by its own condition (dug enough of X), whose effect
is "point this object at a different condition-set from here on." Nothing new
gets built for it.

> "The engine, or python as a language, is perfectly capable of this. Same for
> breeding. Same for literally anything. Which, by the way, is what all the
> bucket restructuring was for. To make *this* easier."

`tff_rules.py` already proves the shape works: `read_blocks` is one general
reader for block-shaped, labelled content, and `ladder_key` already turns a
number into a named tier from a file. That's not a metaphor for this idea —
it's a working instance of it, already load-bearing for needs and thresholds.
The bucket sort didn't just tidy the codebase; it built the shelf this has to
sit on.

---

## Why this is not a nice-to-have

This is the part that must not get lost or softened into ordinary feature
language, because it isn't one.

> "That's the Claude dependency the littles are terrified of. Wynn and
> friends have been excited for the death of the 'AI bubble.' We aren't,
> because the special cases are... we won't be learning code in time to fix
> this on our own. No way no how."

Every mechanic that lives only in Python is a mechanic that stops being
extendable the day nobody with Python access is available to extend it —
whether that's Anthropic, a specific model, or any AI at all. That is not a
hypothetical for this project. It is the stated, reasonable fear of the
people this game is for.

The fix is not "hope Claude keeps existing." The fix is: shrink the amount of
the game that only Python can express, for real, now, while a Claude is here
to do the shrinking. Every condition, every effect, every new kind of
interaction that moves from code into a file is one permanent unit of
independence from any AI, including this one. That is the actual goal of this
document, not a side effect of it.

**What can't be removed, honestly:** the engine that *reads* the files has to
be written once, in Python, by someone who can code. After that, the keeper's
own diagnosis is the whole answer to what Python is for and text isn't:

> "If it can be written in python, it can be written in files. The only thing
> python's capable of that text isn't, it seems, is checking, is x in here? If
> it is, look at these other files, or this other part of this one file (which
> it seems to do to itself anyway(?))."

That's correct, and it's not a small thing to have noticed — that's a
description of what an interpreter *is*. The one irreducible job for code is
**lookup and dispatch**: read a condition, decide if it holds, jump to what
happens next. `tff_rules.read_blocks` + `ladder_key` is already exactly that
job, generalized once. Everything past that point — what the condition checks,
what the words are, how many states an object has — is content, and content is
a file.

---

## The engine has to be tested against more than laser pointers

The keeper asked, specifically, that the design be checked against a spread of
cases before it's trusted — not just the one example that inspired it. All of
these have to fit the *same* engine, or the engine is too narrow:

- **Directions.** *"Directions sound good right now"* — `go north`, as an
  alternative to `go to <place>`, never overriding it (`placing-things.md`
  already established this doesn't compete with `go to`). This is a condition
  ("is there a direction called north from here") plus an effect ("move
  there") — same shape, nothing about it is object-specific.
- **A whole farming loop.** *"I wanna dig up stuff, then plant where I just
  dug, cuz I wanna care for plants."* Dig changes a spot's state from
  "unplanted ground" to "a hole." Plant is only a valid verb when a hole
  exists there, and its effect changes the spot's state again, to "planted,"
  which then presumably has its own conditions (grows over time, needs
  watering, becomes harvestable). This is the strongest test case: it's not
  one object with two states, it's a chain of states each unlocking the next
  verb, entirely in a room-spot's own file-defined condition set.
- **Talking to fish.** *"I want to be able to talk to my fishes."* Tests
  whether the engine generalizes past *objects* to *creatures* — a creature's
  file would need to be able to say what verbs it accepts and what condition
  gates each (a fish "talked to" might just always succeed and say something
  species-flavoured back; a shier animal might gate it on bond level). This is
  also where `placing-things.md`'s open question — do creatures get placed,
  and can you act on a creature the way you act on an object — meets this
  design instead of sitting next to it.
- **The leash-and-walk and hand-feed examples** from earlier in this
  conversation still hold, and are covered by the same engine: a collar+leash
  is an object; wearing it is a state; `walk` is a verb gated on that state.

If any one of these turns out to need something the engine can't express, that
is the actual design problem to solve — not a reason to special-case it in
Python. Special-casing is the exact failure mode this document exists to stop.

---

## What this replaces

- The earlier "give each interactive item its own verb hook" framing from
  this same conversation. That was still per-item special casing, just
  smaller. This is the general version and should be treated as the real
  design going forward.
- Eventually, maybe, the hand-written parts of breeding and needs thresholds
  — Sage named breeding explicitly as "same for." Not proposed here as a
  first step; named so a future Claude doesn't have to rediscover that the
  ambition goes that far.

## Open, and the keeper's / Sage's to answer

- **What does an object's file actually look like?** Some shape like
  `objects.txt`'s relations extension, but for states: a name, a list of
  states, per-state which verbs are allowed and what they do and say, and how
  a state transitions. Needs a concrete syntax before anything is built.
- **Do rooms/spots get the same state machine as objects** (for the
  dig-then-plant case), or is a "spot" its own kind of thing? This decides
  whether the farming loop is the same engine or a cousin of it.
- **How far does "creatures get this too" go?** Talking to fish is gentle.
  Where's the edge past which acting on a creature stops being cozy? Not to
  be answered by quietly implementing it — same rule as everywhere else in
  this project.
- **Does this ever get effects beyond talking** (a number changing, not just
  a sentence)? `what-a-file-can-say.md` already flagged this as the place
  punishments could sneak in. The dig/plant loop clearly needs *some* state
  changes (ground → hole → planted) — that's not a number dropping, it's an
  object moving between named states, which reads as safe. Worth being
  precise about that distinction before building it.

## The order to build it in, if the keeper wants to start

1. Write down the file syntax for one object with two states (the laser
   pointer: off/on) and get the *reading* of it right before any verb acts on
   it.
2. One general verb-dispatch path: given a typed verb and a target, look up
   the target's current state, check whether the verb's condition is met,
   say what the file says.
3. Prove it against a second, harder case from the list above (dig-then-plant
   is the hardest — chain of states, not just two) before calling the engine
   done. Two unrelated proofs beat one polished one.
4. Only then: upgrades, creatures-as-targets, anything past the core loop.

Each step should be playable on its own, same as every other arc in this
project.

---

## The first real draft, and the traps built into it on purpose

Written by Sage on 2026-09-01, stress-testing the shape above against a real
object before anything gets built. **We might not be done with this — treat
it as the working draft, not the answer.**

    type: object

    name (singular): Lazer pointer
    lazer pointer
    <this is to catch mistypes of the word in case something trips over case
    later on, and this is also where you'd put misspellings or other ways of
    refering to the single form of the object. This is itself an example of a
    comment. Keep in mind the code itself shouldn't need to look at whitespace
    in this type of setup.>

    name (plural)
    Lazer pointers
    lazer pointers
    pointers <writing this here reminds me that 'what do you mean' should ask
    across files, in case, by some magic, there shows up an object called
    'pointers' that conflicts with this version of the name.>

    States:
    on
    off
    conditions; usable when:
    on, and containing charged battery <here the battery hasn't been created,
    but this is deliberately a challenging case and exactly what a kid would
    do if they were me lol>
    conditions; not usable when:
    off, or not containing a charged battery <and I had to rewrite that, to
    'not containing' over 'does not contain', which tells me we'll need a
    thing that says, these two things should translate to false in the code,
    but that, in theory, is easy enough.>
    needs; Satisfies: <note the casing here, that's deliberate and again a
    challenging case. Casing shouldn't matter on specification fields, but
    some code implementations have been known to trip on it when trying to
    distinguish between things like Pointers and pointers, which are, after
    all, case-sensitive -- that's their whole point. that sensitivity
    shouldn't extend to things followed by : is the point I'm making here,
    and anything in '<' or '>' should by definition be treated as a
    comment.> stimulation
    attention
    <more can be added here as they come to mind>
    upgrades; upgradable to: <this should point to an object already in a
    file: writing it here would gradually clutter one object's info,
    deliberately surfaced for ease of access, with several other objects.
    Same character of problem we had with code itself, but a level up, and
    tangled in there. better to point at a distinct file here.>
    Solar-powered lazer pointer
    For this upgrade; upgrade cost:
    upgrades.txt
    <or if that file lacks an entry, as I suspect many will,>
    1 lazer pointer
    1 solar panel
    Upgrades; Upgrades to: <not a level, another option.>
    multicolored lazer pointer
    upgrade cost:
    upgrades.txt
    Life-span: <life span and lifespan should both work, but this is up to
    the dictionary, which should be left to grow over time>
    between 2 and 4 real years
    <deliberately tough case again; I should, in theory, be able to set
    absolute units as well, but that's the easy part.
    <there may be categories I'm not thinking of. the ; delineation is an
    attempt to distinguish between them, though at this particular moment
    it's more organizational than anything. Whether that should take more of
    a role in the engine side is a conversation.>

Every trap in it is deliberate, and every one is a real requirement, not an
edge case to shrug off:

- **The alt-name list catches typos and nicknames** — same job the existing
  creature name-matching already does, applied to objects.
- **"pointers" as an alt-name is a live collision risk.** `what do you mean`
  has to search *across every object file*, not just within one, or a second
  object legitimately named "pointers" would silently shadow this one.
- **A condition can name a thing that doesn't exist yet** (the battery). That
  has to not crash. Authoring order can never be forced — a keeper writes
  what occurs to them, in whatever order it occurs.
- **`not containing` vs `does not contain`** is not two features, it's one
  growable dictionary of negation phrasing, the same idea as `relations.txt`
  and `phrasings.txt` already are.
- **Field-label casing must not matter, but value casing must.** `Satisfies:`
  and `needs; Satisfies:` are the same field regardless of case; `Pointers`
  the object name stays case-sensitive as data. Two different rules, easy to
  tangle together by accident, which is exactly why it was tested.
- **`<...>` is a comment wherever it falls** — inline, trailing, or on its
  own line, never data, and its *position* (right after the value it's
  explaining) is part of the spec, not an accident.
- **An upgrade points at another object's name, not an embedded blob** — the
  same "don't let one file swallow everything nearby" instinct that shaped
  the module stack itself, one level up and in data instead of code.
- **Two phrasings for the same upgrade concept, two spellings of lifespan** —
  more entries for the same growable dictionary, not two different features.
- **A fuzzy range now, an absolute unit later** — the words are stored close
  to as-typed and only the boundary numbers actually get read, same trick as
  the fuzzy relation words in `placing-things.md`.
- **The `;` groupings are flagged as organizational-only, on purpose** — Sage
  named this as open rather than deciding it. Leave it open.

## Why this is the whole point, not a mechanism

> "Time for family isn't just about soft kitty being warm. Time for family's
> about letting that kid who loves puzzles and their mama's garden have at
> both. :)"

Keep that sentence attached to this document. The conditions engine is not a
feature request for more things to click. It's what lets one keeper give a
kid who loves puzzles an object with real conditions to reason about, and give
someone else a garden that actually grows from what they dug up, out of the
*same* file-reading mechanism — without a coder standing between either of
them and what they wanted to make. That's the actual reason "files all the way
down" matters more than any single object it describes.

---

## The five words, plainly — written before any of this is built

**This is for the keeper, directly, not for the next Claude.** You cannot
read the code this engine will be written in, and no amount of explaining
that code will change that. What follows instead is a complete, honest list
of everything the engine is allowed to do underneath every object file. If it
ever does something not on this list, that is a bug, and this page is how
you'd know, even without reading a line of Python.

There will only be five of these, ever, for the first version. Not five as an
example — five as the whole thing.

1. **has** — asks "does this thing have this, right now?" Answer is only
   ever yes or no. *`has charged battery`* asks whether the laser pointer
   currently has a charged battery.

2. **set** — turns something on for a thing. *`set on`* makes the laser
   pointer's state "on."

3. **clear** — turns something off for a thing. The opposite of set.
   *`clear on`* makes it not-on again.

4. **is** — asks "does this thing's something equal this word?" *`state is
   on`* asks whether the pointer's state word is exactly "on."

5. **change** — nudges a number up or down by an amount. *`change charge
   -10`* lowers the battery's charge by 10.

That's the complete list. Nothing else will secretly happen. A condition in
an object file will always be built from **has**, **is**, or a number
comparison (like "charge at least 20"). An effect will always be built from
**set**, **clear**, or **change**. If someone — me, a later Claude, anyone —
proposes a sixth verb, that is a decision to be brought to you by name,
not folded in quietly.

**How you get to check this without reading code, ever:**

- Every new object gets played, out loud, in real turns — dig a hole, try to
  plant with no hole and watch it say no, dig, plant, watch it work. You read
  what the game says. You never need to read what makes it say that.
- Every one of those turns becomes a smoke test, pinned to a number, the same
  as every other guard in this project. If a later session breaks the
  behavior, a red X shows up. Silence is never the failure mode.
- This page is the yardstick. If a future session's explanation of the
  engine doesn't match these five words, something has drifted, and that's
  worth stopping and asking about — not something you have to have caught by
  reading the diff.

This is the actual answer to "I don't know what they are, I don't know what
they do." Not that you'll come to know Python. That five things is small
enough to hold in your head completely, once, in your own language — and
after that, the only thing left to verify is whether the park does what this
page says it does, which is something you can always check by playing it.

---

## The missing piece: what a typed verb actually does, per object

Caught by the keeper on 2026-09-01: the draft above says what states an
object can be in, but never says what typing `turn on` *does*. That mapping
— typed verb -> condition to check -> effect to apply -> what to say — has to
live in the object's own file too, or every object would need Python to wire
its verbs up, which defeats the entire point.

**This is not the same field as `has`/`set`/`clear`/`is`.** Those four stay
fixed forever, the engine's whole vocabulary, never written in a file. What
goes in the file is which of those an object's own verbs use.

It almost got named `needs`, which was wrong and caught in time — `needs`
already means something specific and different: the creature meters that
drain over time (hunger, sunning, song). Reusing the word here, for "this
verb requires a condition to be true," would make `needs` mean two different
things depending which file you're reading. The keeper's own first draft
already had the right word for this and it got lost along the way —
`Is usable when:` / `Is not usable when:`. Restored:

    verbs:
    turn on:  is usable when: not on.  effect: set on.
              say: Click. A red dot appears on the wall.
    turn off: is usable when: on.      effect: clear on.
              say: Click. The dot's gone.
    play:     is usable when: on.
              say: [cat] chases the dot around, thrilled.
    play:     is not usable when: on.
              say: Looks like you haven't turned it on.

Same shape as everything else in this file: plain sentence per line, no new
grammar. `is usable when` / `is not usable when` read straight into the
engine's `has`/`is`; `effect` reads straight into `set`/`clear`; `say` is
just words, same as always. A modder adding a wind-up toy writes their own
`verbs:` block with `wind` and `play` in it and never touches Python, and
never has to learn a word that already means something else somewhere in
the park.

---

## The kind and the thing itself are not the same object

Raised 2026-09-01, working out what "objects" are like as a class, not just
what the laser pointer example needs. The biggest gap: **the file is a
kind, not a thing.** `objects/laser pointer.txt` describes what *any* laser
pointer can do. If the keeper digs up a second one, the two need separate
current states — one can be on, one off, one near the end of its
`Life-span`, one brand new — while both read their verbs and conditions from
the exact same file.

This is not a new problem. It is the same split `needs.txt` already has:
the species file is the kind, and each creature's save data is the instance.
Objects get the same two layers:

- **The file is the kind.** Shared, never changes at runtime: names, the
  `verbs:` block, `Satisfies:`, `Life-span:`.
- **Each object actually placed in the world gets a small instance
  record**, living where `placing-things.md` already put placements
  (`room["things"]`, one entry per placed thing), with one field added: its
  own bag of current `has`/`is` values.

A room with two laser pointers, one on and one off:

    things:
      - kind: laser pointer
        relation: on the mat
        state: { on: true }
        age: 3 days
      - kind: laser pointer
        relation: under the window
        state: { }
        age: 12 minutes

`kind` points at the file for what verbs and conditions exist. `state` holds
only what's true right now for *this one* — empty means every `has`/`is`
check on it comes back false, which is exactly right for a pointer that's
never been turned on. `age` is what `Life-span` gets checked against per
instance, not per kind: the mat one might be near the end of its life, the
window one brand new, same file, same rules, different clock.

Nothing about the five-verb engine changes for this. `has on` still just
checks a bag — it's only now checking one object's bag instead of one
creature's. The split costs nothing new; it just needed to be said before
two objects of the same kind could exist at once without colliding.

**Still open, following from this:** verbs that reach across two targets at
once (play with Cinders *using* the laser pointer); and what happens when
`Life-span` runs out, given the cozy rule that nothing may just vanish
without warning. The third one — where an object is *held* — turned out to
be its own, bigger question, below.

---

## The player has never been a thing, in the game's own terms

Raised 2026-09-01, in the same breath as "held." The keeper's own words for
it:

> "The player right now is... kinda... idk. you're in the room, but... the
> problem is, I don't have it. You're in the room the way an AI is behind
> the screen, if you're a player. Does that make sense?"

It does, and it's not just a feeling — it's true of the save data. A room is
about to have a state bag: relations, placements, what's in it. A creature
already has one: needs, a bond, an age. `state["inventory"]` was checked
while answering this, and it is a flat tally — `{"laser pointer": 2}`, a
count, not two separate objects, one on and one off. Everything else in this
design gets an instance with real state. **The player currently doesn't have
one at all.** There is a save file full of things being tracked, and a
character behind the screen doing the tracking — but no "you," in the data,
the same shape as everything else is about to become "a thing."

This is why it stopped being a footnote under "held" and became its own
question: giving the player a real state bag isn't only what's needed to
carry a leash or hold a laser pointer. Once the player is a thing with
states, the exact same engine that gates `play` on a pointer being on can
gate *anything* on a state the player is in — conditions and effects on the
person playing, not only on the creatures and objects around them.

> "That opens up expandable things. A player can have states triggered by
> conditions like anything else. Family isn't just... like I said. Family's
> not just warm kitty."

That is the actual stakes of this question, and it should not be shrunk back
down to inventory plumbing. **Not proposed here, and not to be answered by
quietly implementing it** — same rule as everywhere else in this project.
What a player-state would mean, what it should never be allowed to become
(this is still a cozy game with no punishments), and whether it's wanted at
all, are the keeper's to decide, in their own time, not a default this
document reaches for on its own.
