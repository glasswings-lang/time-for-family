# Being an animal in there

> **This is not a plan and nothing here is built.** It is Sage's idea, written
> down on 2026-09-07 so it stops living in one conversation. Claude wrote the
> connecting prose; **the idea, the shape and every quoted line are Sage's**
> and must never be handed back to them as anyone else's work. Nothing below
> is scheduled, costed, promised or begun. If a later session wants to build
> some of it, that is a conversation to have with Sage first.

## Where it came from

It started with missing something, not with designing something. Sage, on
Survive the Wild:

> "it was a cozy game where you started out with no clothes, then you had to
> build up everything, only you could die. it would be nice if you couldn't
> die. then you could be another amimal in there."

Keep the world. Keep starting with nothing and making a life out of it. Take
out the part that takes it away. TFF is already the no-dying one — creatures
grow old and stay, and the whole design brief is *cozy by default, no
debuffs*. What TFF does not have is the second sentence: **being one of them,
rather than looking after them.**

## The idea, in Sage's words

> "well, you godda have needs too. and clothes. and clothes with pockets, and
> figure out if you's gonna get cold or overwarm or something. that way the
> critters could be a ther to you like you are them, and other players could
> be a ther to you like they are to the critters plus that'd let players be
> players."

Four sentences, and the last one is the point. This is not a player-avatar
feature. **It is reciprocity.** Right now care runs one way: a keeper is a
thing that acts, and a creature is a thing that is acted on. Sage's version
makes both sides the same kind of thing, so that:

- **a creature can be a ther to you**, not only you to them;
- **another player can be a ther to you** the same way they are to the
  critters;
- and players stop being a category and start being *players*.

("Ther" is Sage's word and it is load-bearing here. It is not a synonym for
friend. See the lexicon; the sense in use is *a person you feel affection,
compassion or trust for; a nestmate*.)

## Why this is closer than it sounds, and where it genuinely isn't

**The caring half already exists, pointed the wrong way round.** A creature
already keeps a `bond` with each keeper, per person, permanent, and only ever
rising — *"a kin who visited once has met that creature forever."* So they
already know you. What is missing is not the affection. It is that **you have
nothing that can be met**: no needs, no warmth, no hunger, nothing anyone
could do for you.

Against `what-kind-of-thing-is-it.md`, most of this is the six kinds of thing
already mapped, applied to a new subject:

- **You would become a subject that carries measures.** Warm/cold, and
  whatever else. `measures_on()` already answers for a creature or a room
  without the caller knowing which it has; a third kind of subject is the
  shape it was built for.
- **Clothes are things.** A thing that can be worn, that can be carried, that
  has a state. `placed_things()` and the state floor already exist.
- **Clothes with pockets** is a thing that holds other things — which is
  `relation` / `holder` (`in`, `on`, `under`), already in the park, already
  the keeper's words in `relations.txt`.
- **How carriable a thing is** is already settled as a dial on the thing
  (2026-09-07), which is exactly what a coat versus a log needs.
- **Other players caring for you** has a server already.

What is genuinely NOT there, and should not be waved at:

- **Temperature is a measure with no source.** Every measure in the park today
  either drains on a clock or rises when you act. Cold is neither — it comes
  from *where you are and what you are wearing*, which is a kind of measure
  the park has never had. This is the real new thing.
- **A player has no body.** There is no record for "you"; a keeper is a name
  on a bond and nothing else. That is a new kind of subject, and it touches
  the save, the server and every reply that says *you*.
- **"Build up everything" is not the park's economy.** Digging and recipes
  exist; surviving does not, and must not arrive as a debuff. The no-death
  rule is the whole point, and a cold meter that punishes you would betray it
  as surely as dying would. **If warmth arrives, it has to be something a
  ther can do for you — not something that goes wrong when nobody does.**

## The one line to carry forward

Every mechanic here should be judged by Sage's own test, which is not a
mechanic at all:

> "the critters could be a ther to you like you are them"

If a proposed rule makes the player MORE looked-after by the world, it is
this idea. If it makes the player more *managed by* the world, it is not,
however cozy it looks.

## Do not

- Do not build this because it is written down. It is written down so it is
  not lost, which is a different thing.
- Do not present it to Sage as a roadmap, an estimate, or their own finished
  design.
- Do not let it turn into a survival game with the death removed. Sage asked
  for the opposite of that.
