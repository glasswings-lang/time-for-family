# One idea of a thing

> **Design, not a plan. Nothing here is built.** Written 2026-09-07 with Sage,
> who supplied every load-bearing idea in it. Claude wrote the prose and did
> the reading; the model, the corrections and the standard it is measured
> against are Sage's and are quoted. A previous Claude being confident in
> Markdown is not evidence — and two of the ideas in this note replaced things
> Claude was about to build wrong.

## The requirement, in Sage's words

> "we have objects, *types* of objects, rooms, *types* of rooms, animals,
> *types* of animals. and now we're gonna layer days, and times of day onto
> that. What if, without you, I decided, hey, I want a whole new catigory that
> effected the day, and the room type, I.E: rainfall doesn't effect a chicken
> coop the way it would effect a pond, and it wouldn't effect either of those
> the way it would effect a house. [...] See why the engin needs not to insist
> what's possible? This kind of idea rampage isn't gonna stop after you lol"

And the escalation that shows why a fixed set of nouns cannot survive it:

> "what if I go back and go, wait, it's effecting the buildings, not the
> animals, it should, especially if someone left a window open and a cat's
> supposedly sunning herself on the sill. You can't, it's raining. You can,
> however, get wet. It's that kind of sprawl"

**That is the standard.** Not "can a moment ask about a room" — that is a
feature. The standard is whether the keeper can invent a noun the engine has
never heard of, and have it matter to the nouns that already exist, without a
coder.

## What is actually wrong today

TFF has a fixed list of nouns: animal, room, object. A new *type* of room is
easy. A new *kind of thing* is impossible. Rainfall is none of the three.

Worse, the categories are not even declared. `measures_on` decides whether it
has an animal or a room **by looking for a `species` key in the dict.** That
is not a category system; it is a guess that happens to work.

What is right, and it was more luck than design: the three floors built on
2026-09-06/07 are all **noun-blind**. `measures_on`, `thing_state` and the
marks all take "a subject" and do not care what it is. They would work on a
rainfall as happily as on a cat. The foundation is already the right shape;
only the list of what exists is welded shut.

## Hearthkeep already answers most of this

`C:\git-src\Hearthkeep`, Sage's other engine. Its own `content/dictionary.txt`
states the model plainly:

> "The engine itself only needs two fields to do its job: **name** — how the
> engine finds and identifies a spark; **activity level** — whether the engine
> runs events against this spark. Everything else — age, life stage, type,
> emotions, needs, relationships, whatever a modder invents — is just numbers
> and values. The engine does not know or care what they mean."

And: **"Unknown block names are carried as custom data without error."**

That is the entity-component pattern without the jargon, written two months
before this conversation. Larch needs no new category because there were never
any categories. The whole engine vocabulary is about thirty phrases — more
than, less than, is, has, not, change, set, clear, spawn spark, queue event.
The *language* is tiny. What Sage calls going fancy is only the `***event***`
wrappers, i.e. the syntax, not the model.

`queue event` is worth noting separately: effects that schedule rather than
cascade. That is the deferred-tick answer to runaway loops, already present.

### Where hearthkeep stops, and it is exactly where the rain goes

**Relationships are encoded in the NAME of a number** — `bond-with-mara`. That
works for two things that already know each other. It cannot express rain →
building → open window → sill → cat, because there is no structure to walk,
and an event only ever sees two sparks at once.

**TFF has the missing half.** `placing-things.md`: things are stored *on* /
*in* / *under* / *beside* other things, with `affordances_of` deciding what a
thing can hold. It is only used for pebbles and baskets today, but it is a
real relation graph, and it already uses the word affordance.

So this is not a rewrite from nothing. It is **hearthkeep's data model, TFF's
relation graph, and TFF's lighter block syntax** — which also reads better
aloud than `***end event***`.

## The primitive: everything is a reading

Sage:

> "Ultimately everything is on/off. You're either dead-on pitch or off of it by
> x amount."

This collapses more than it first appears.

- A **measure** with named bands (full / low / empty) is a reading.
- A **state** (`on`) is a reading with two bands.
- Hearthkeep's **numbers and values** are one thing, not two: a value is a
  number with two bands, present or absent.

So there is one primitive. **A thing has readings. A reading has a value.
Words name bands of it.** Being hungry, being on, being brass, raining hard —
all the same shape, and the engine never needs to know which is which.

The place it looks like it should strain is relations: *on* and *under* are
not different amounts of one thing. It resolves, and in the direction that
makes the model smaller: **each relation is its own reading.** On-the-sill:
yes. Under-the-table: no. Beside-the-basket: yes, slightly left. Not one axis
with several positions — several axes, each on or off at its own centre, each
with a magnitude if it wants one.

That also vindicates `placing-things.md`'s "relations, not directions":
nothing has to work out what "slightly behind" means, because slightly-behind
is a reading whose value nobody interprets.

## One hop, never a path

A reading may point at another thing (`on: the sill`), and a rule may follow
**one hop** — *where I am*, *what I am on*, *the room this is part of*. Never a
path.

The chain in Sage's example is not written as a chain. It is several one-hop
rules that happen to line up, each written separately by someone not thinking
about the whole:

    Larch gets in
    when: it is raining
    when: the window is open
    do: the nook is wet

    Caught out
    when: where I am is wet
    do: I get wet

Nobody mentions a cat, a sill, or five steps. Close the window and the cat
stops getting rained on, and no rule about cats and windows exists.

### Where one hop breaks, and why it does not matter

It breaks on **support**, and things already nest that deep in shipped code
(verified: a post on a basket, a basket on that post). A cushion on the sill,
the cat on the cushion, the sill wet — one hop from the cat reaches the
cushion, which is dry. Two hops needed.

The fix is not longer paths. It is that **the world spreads rather than being
queried**:

    Soaking through
    when: what I am on is wet
    do: I get wet

One hop, running on everything. The sill is wet, so next turn the cushion is,
so the turn after that the cat is. Three steps, three turns, each visible.

**This is the constraint that keeps the whole thing debuggable, and it is the
reason to accept it deliberately rather than reach for path queries later.**
Ask why the cat is wet and the answer is one sentence: the cushion under her
is wet. Ask again: the sill is wet. Ask again: the window was open. A chain
you walk backwards one plain sentence at a time, instead of a simulation held
in the head all at once. Immersive sims are famously hard to debug for exactly
the reason this avoids — and here the person who must notice when it goes
wrong cannot read code.

It is also how wet actually behaves. It soaks through, and it takes a moment.

## Two things Claude had wrong, corrected by Sage

**Sun is not the absence of rain.** A draft rule read `when: where I am is not
wet`, which would have let a cat sunbathe indoors during a downpour the moment
somebody shut the window. Sage: *"closing the window doesn't magicly make the
sun come back lol"*. Sunning needs **sun** — its own reading. The window only
governs whether the rain gets in. Same shape as the earlier playfulness
mistake: when two rules seem to fight, or one reads oddly, suspect the value
before the rule.

**A basket with something on it is a different basket.** A real shipped bug
was found here: `holder` is stored as a NAME, so with two cozy baskets, putting
a post on "the cozy basket" marks the spot full on *both*, and nothing can go
on the second. Claude proposed giving holders ids. Sage:

> "the shipped bug should have changed the basket's state, that's fucking
> weird. basked with thing in/on it is different from empty basket"

Which is better, and is Sage's own rule from the day before, applied where it
had not been: **things stack while they are identical; one that has become
different stands on its own.** Built for pockets only. A basket that has
something put on it has become different — individuate it then, and the
ambiguity never arises, because there is only one basket with a post on it and
"the cozy basket" means the plain one.

And then Sage sharpened it again, and this is the version to build:

> "It's not even that the basket is... it's a cozy basket with something
> inside. that's different"

**Not a flag on the basket. What is inside it is part of what it IS.** The
park says this today, and it is worth reading aloud to feel the problem:

    In here: cozy basket, cozy basket, and scratching post on the cozy basket.

Three flat items, two of them identical, and a post on an unknowable one of
them. What it should be is *two* things: **a cozy basket with a scratching
post in it, and an empty cozy basket.**

So containment is not a property hung off a thing. It changes:

- **what the thing is described as** — one phrase, composed, not two entries
  that the listener has to join up;
- **what it is referred to as** — "the basket with the post in it" should
  resolve, and "the cozy basket" should mean the empty one, because that is
  what a person means;
- **and therefore whether it is still interchangeable** — which is the
  individuation rule falling out on its own, rather than being applied as a
  fix.

Bookkeeping (ids) versus meaning (state) versus identity (what it IS). Prefer
identity; the other two follow from it.

## The order, and the honest cost

This is a rewrite of the spine, not a feature, and it should not be started as
a weekend job or bolted on beside the existing nouns.

1. **Do not add `where:` to moments as drafted.** It would fix four real bugs
   (see below) by hard-coding the exact categories this note dissolves. Fixing
   them the narrow way makes the real problem worse.
2. **Do not build sleep as its own thing.** Another welded noun.
3. Apply the individuation rule to placed things (the basket bug). Small, real,
   and in the right direction.
4. Write the reading primitive against the existing measure layer — it is
   already noun-blind, so this is mostly deletion.
5. Only then, the general thing-with-readings, and the one-hop rules over it.

### The four bugs that are waiting

Found 2026-09-07 by probing rather than reasoning, all one cause — a moment's
subject is always a creature:

- a moment about a room **says its line again every time an animal walks in**
  (the "already said" mark lives on each animal, not on the room);
- a moment about an **empty room never fires at all** — the case where you would
  most want telling;
- a **park-wide moment never fires in an empty park**;
- **animals in the den are invisible to moments entirely.**

## The standard to hold this to

> "See why the engin needs not to insist what's possible?"

If a proposed change adds a noun the engine knows about by name, it is going
the wrong way, however useful it looks.
