# Placing things: relations, not directions

> **Who wrote this, and who it's for.** Claude wrote it, for the next Claude,
> out of a conversation on 2026-09-01. The design is the keeper's and is
> quoted; the structure and every recommendation are Claude's.
>
> **Nothing here is built.** This is a conversation caught before it
> evaporated. The only part that exists is `keep`/`take` — a flat list of
> things in a room — and the first thing this note says is that the flat list
> is the wrong shape.

---

## What this replaces, and why the replacement can't be an improvement

On 2026-09-01 a room learned to keep a thing. Look at a room and it says:

    In here: toy mouse.

The keeper, shown that:

> "We have lists, and this is setting itself up to be more lists. There's
> nothing saying, you know, you are in whatever the room name is. On the wall
> is whatever the thing is. Under the whatever item is this other item, you can
> open this other thing — kind of like Inform does."

They are right, and `rooms-that-are-places.md` had already said so in advance:

> **the description is what the contents add up to.** Those are not one feature
> at two sizes; the second cannot be reached by improving the first.

`In here: toy mouse.` is an inventory line wearing a room's clothes. No amount
of polish turns it into a description, because it is missing the fact a
description is made of: **where the thing is in relation to something else.**

---

## The distinction the whole design rests on

**A compass is navigation. "On the mat" is a relation.** Only the first was
ever rejected.

The keeper's block, from July, was spatial:

> "I'm just not sure how to do it because space, and measuring, and maybe I'm
> caught up in that and not seeing past it."

and the standing rule is *"I don't wanna impose spatial challenges on people"*.
Both are about MOVING THROUGH space — a map, coordinates, a floorplan. Areas
answered that, and answered it correctly.

Relations are not that:

> "They don't need to be compass directions either. They can be relative. They
> can be fuzzy. This whole game is built on fuzzy, and then it'll be fine. Like,
> put the lamp slightly behind and to the left of this other thing. Then it's
> just limitless as a file. You're not coding it in degrees. You're not doing
> anything crazy like that. You're just putting it in a file."

Inform has no coordinates for `on the shelf` either. It has a relation and a
flag. That is the entire mechanism, and it imposes nothing spatial on anybody.

**And it does not compete with `go to`:**

> "If we can do directions and have them not necessarily override the go to x
> place thing, but just have them be an alternative."

`go to` moves YOU between rooms. Relations place THINGS inside one. They never
touch the same sentence.

---

## THE IDEA THAT MAKES IT CHEAP: fuzzy words are stored, never interpreted

This is the part to not lose.

`slightly behind and to the left of the basket` is stored **as typed**, echoed
back in the description **as typed**, and the game never computes anything from
it. What the game actually knows is one canonical relation (`behind`) and one
holder (`the basket`). Everything else is the keeper's prose riding along.

So:

- there is no geometry, no angles, no degrees, no collision;
- "slightly", "just", "a bit", "right" cost nothing and can be invented freely;
- a modder adding `wedged under` gets a working phrase without any code;
- and the description reads like a person wrote it, because a person did.

**The moment anything tries to REASON about "slightly", this design has failed.**
Two things behind the same basket are both behind the basket; the game does not
know or care which is more behind. That is not a limitation to fix later. It is
the reason the whole thing fits in a text file.

---

## The pieces

### 1. Relation words live in a file

`park_words/relations.txt`, in the shape every other word file already uses:

    on = on
    on top of = on
    under = under
    underneath = under
    beneath = under
    in = in
    inside = in
    behind = behind
    in front of = in front of
    beside = beside
    next to = beside
    by = beside
    above = above
    below = below
    between = between

Left is what you type, right is which relation it means. Translating the game
is switching the left column. The right column is the small closed set the game
reasons about — and it is small on purpose.

### 2. A thing says what it affords, and how much

`objects.txt` is already `name | description`. A third field extends it, and a
two-field line keeps working exactly as it does today:

    sun-warmed mat  | A square of warmth in any room.        | on 1
    cozy basket     | A woven basket lined with soft fabric. | in 2
    scratching post | Sisal-wrapped, well-loved.             |
    toy mouse       | A felt mouse, slightly nibbled.        |

`on 1` = one thing may sit on it. This is the lamps rule:

> "So that if you have more than one thing, you can't stack lamps, for instance,
> on top of each other."

A thing that affords nothing can still be placed NEAR things — see the next
point, which is what stops this ever dead-ending.

### 3. `beside` is always available, and that is a cozy-rule requirement

Every thing affords `beside`, `near`, `behind` and `in front of` without
declaring anything, because those need no surface — they are just "somewhere
around it". Only `on`, `in`, `under` and `above` are capacity-limited, because
only those are claims about a physical spot.

**This matters more than it looks.** It means there is always somewhere to put
something, so placing a thing can never hard-fail. A park where you can run out
of places to put things would be a park with a failure state, and this game does
not have those.

### 4. When a spot IS taken, the park offers what is free

> "It can just tell you when the directions are gone and help you get some
> available things. I think that's the kind of logistics they're after, not
> space stuff."

    > put the lamp on the sun-warmed mat
    The mat's already got the toy mouse on it. You could put the lamp beside
    it, or under the mat, or just in the room.

Not a refusal — an offer, in the same shape as every did-you-mean the park
already gives. **Logistics, not physics.** The game is helping you arrange a
room, not simulating one.

### 5. Placing is optional

> "Not so that you have to type specifically for where something is, but so you
> just know where it is in space."

`put the toy mouse in the nook` must keep working exactly as it does now, and
land the thing loose in the room. Saying where is an enrichment, never a
requirement. A keeper who never types a relation should never notice this
feature exists except that their room descriptions read better.

### 6. The description is then generated

    You are in the nook.
    A cozy basket sits by the wall. Curled up inside it is Cinders.
    On the sun-warmed mat, a toy mouse.
    Luna is asleep under the window.

Every sentence shape is a line in a word file. The park assembles; the keeper
writes. That is the same bargain as `describing.txt` and `how_close.txt`.

---

## What this will cost, honestly

- **`room["things"]` changes shape** — from a flat list to a placement each
  (`{item, relation, holder, as_typed, from, at}`). It is one day old and
  nothing depends on it, so this is the cheapest this change will ever be.
- **The room view becomes prose, and prose is longer.** For a screen reader
  that cuts both ways: it reads far better and it must stay short. The
  aggregation cap does not go away, it changes shape — probably "name the few
  that are placed, tally the rest".
- **A holder that leaves.** If the mat is picked up, what happens to the mouse
  that was on it? Simplest answer, and probably right: the mouse comes loose
  into the room, and the park says so. Anything cleverer is a rabbit hole.
- **Between takes two holders.** It is the one relation with a different shape,
  and it can safely be LAST — everything else works without it.

---

## Open, and the keeper's to answer

- **Does a placed thing DO anything?** Inherited from
  `rooms-that-are-places.md` and still the biggest question in this arc: a cat
  post that only reads well is decoration; one that meets the sunning need makes
  furnishing MATTER. It also decides whether capacity is cosmetic or load-bearing.
  Not to be answered by quietly implementing it.
- **Do creatures get placed too?** The example above has Cinders in the basket
  and Luna under the window, which reads beautifully — and means creatures need
  a placement as well as a room. Possibly the best part of the whole idea, and
  definitely not free.
- **Can you place a thing on a CREATURE?** ("put the blanket on Luna.") Cosy,
  obvious to try, and needs a rule.

## The order to build it in

1. Relations file + a third field on objects, with the two-field lines still
   working. Nothing visible yet.
2. Placement stored and echoed back, still one line, still capped.
3. The generated description, sentence shapes in a word file.
4. Capacity, and the "that spot's taken, here's what's free" offer.
5. `between`, and creatures-as-placeable, if the keeper wants them.

Each step is playable on its own, and each one is worth having even if the next
never happens.
