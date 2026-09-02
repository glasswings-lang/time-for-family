# Rooms that are places, and houses that are yours

> **Who wrote this.** Claude wrote it, out of a conversation on 2026-08-22.
> The dissatisfaction and the decisions are the keeper's and are quoted; the prose,
> the structure and every recommendation are Claude's. Being written down is
> not evidence that it is right.
>
> **Nothing here is built.** This is a conversation caught before it
> evaporated, not a plan.

---

## The complaint, which is the useful part

The keeper, on being offered "room descriptions" as a queue item:

> "My hope was to not tack on room descriptions, tbh. It was to build them
> from the ability to keep things, to use them to decorate things, to,
> eventually, build objects. Right now, rooms are concepts. There's huge
> levels of abstraction between this is a room and this is a *space*... No
> room has slots alone supporting its occupants, as a small example."

That last sentence is the diagnosis. A room today is:

    name, type, slot_count, meters, allowed_species

`slot_count` is a bare integer. Nothing in the room is the REASON a creature
can be there. No perch, no cushion, no nest -- just a number that went up when
you spent things.

**And the things really are spent.** A room type has a build recipe (four
twigs, three feathers, three leaves). `expand` spends treasures or commons for
slots. So materials already go IN. What happens is they dissolve into an
integer. That is the abstraction gap, precisely located: the park has digging,
materials, recipes and spending, and **no memory of what you made.**

A description written into a field would be a label on a concept. What the keeper
asked for is the opposite direction: **the description is what the contents add
up to.** Those are not one feature at two sizes; the second cannot be reached
by improving the first.

## The one missing brick

**A room cannot hold anything.** Everything else stands on that:

- *decorating* is things-in-a-room;
- *a cat post meaning something* is a thing-in-a-room that meets a need -- and
  needs became data in August, so the hook already exists;
- *extending a house* is what `expand` already does, except the materials stay
  as things instead of becoming an integer;
- *a description you can read* is generated from what is in there.

The order the keeper gave, and it is the right one: **keep, then decorate, then
build objects.** The first brick is somewhere for a thing to live that is not
your pockets.

### Needs are the hook, and this is the strongest connection here

A cat's needs are `Sunning` and `Coming when called`. **Sunning is not
something you do to a cat -- it is something a PLACE affords.** A window, a
warm flagstone. Today every need is topped up by an action. In the world
described here, some needs would be met by the room having the right thing in
it, permanently.

That is what makes furnishing matter *without anything having to decay*. No
chores, no upkeep, no debuff. You put the sunbeam in and the cat is warm. It
fits the cozy rule instead of fighting it.

### The tension to watch, which is the keeper's own rule

A room full of objects is a wall of text for NVDA, and "furnish every room" is
exactly the completionist pull `CLAUDE.md` warns about. Not fatal -- the
roll-call caps already solve the same problem for creatures, and the answer is
probably the same shape -- but it is what would make this unpleasant if it were
got wrong.

---

## A house is not a floorplan

The block was spatial:

> "I'm just not sure how to do it because space, and measuring, and maybe I'm
> caught up in that and not seeing past it, or missing some other solution."

**Recommendation: drop measuring entirely.** It is the part that would make
this clunky, inaccessible, and the very thing the keeper said they do not want to
impose on people ("I don't wanna impose spatial challenges on people"). MUDs
have had houses for forty years with no coordinates. A house is not a shape. It
is *a set of rooms that belong together, and belong to someone.*

**Which is an area with an owner** -- and areas already exist, already group
rooms, and can already be set from inside the game.
[areas-and-neighbours.md](areas-and-neighbours.md) records, in the keeper's own
words from July, that players would tend their own areas and that the shape of
the park becomes the boundary between people's projects. That was houses all
along. The open question sitting in that file -- *"How does an area get an
owner? Nothing in `areas.txt` records a person"* -- is the missing half.

So the kin-and-players part is far closer than it feels. Most of the
scaffolding is built; it was not known to be scaffolding.

---

## Permission, and why it stopped being the wrong shape

`areas-and-neighbours.md` rejected ownership and locks: *"every one of them is
a rules system with a punishment in it, in a game whose whole premise is that
nothing punishes you. A permission error is a told-off."*

That still holds, and the keeper dissolved it anyway:

> "It feels like there should be a player-controlled list of who's allowed to
> move shit around, who's allowed in, even. That can be gated to like, approval
> for each thing you can individually interact with already. Not in tff_play,
> that'd pile it back up again, but like... somewhere. **That way there's no
> surprises.**"

**The problem was never permission. It was surprise.** A closed door you can
see, on a list you control, is not a punishment -- it is a door. A rule you did
not know about, discovered by being refused, is a told-off. Same mechanism,
opposite feeling, and the whole difference is whether you could see it coming.

That reframe is what makes houses buildable without breaking the cozy rule.

### It converges with the security work; they are one job

[parks-anyone-can-host.md](parks-anyone-can-host.md) says the hard part of a
public park is not TLS, it is **who anybody is**: `tff_server.run_command`
hands the typed line straight to `P.command` with no filtering, there is one
shared password, and holding it means being able to do anything, `reset`
included. Its list is per-player passwords, a park having an owner, and a list
of what a visitor cannot do.

**Houses are that same mechanism at a finer grain.** The security work and the
houses work are not two projects competing for attention. They are one thing --
and the house is what makes the abstract version concrete enough to want.

### Where the gate can actually live -- the honest complication

Not in `tff_play`. The keeper is right, and that file has only just come back under
its own split trigger.

But it probably cannot sit *in front of* a command either. You cannot tell what
`move Cinders to the parlour` touches until you have worked out what those
words mean, and that IS the parser. A pre-filter would have to re-resolve
everything, which is a second parser by another name -- the exact thing
`tff_phrases` is careful not to be.

**Likely shape: the check belongs where the act happens** -- the handful of
engine cores that actually move, build, rename and change things
(`move_creature_to_room`, `expand`, the room-type writers). They are already
the single source of truth for those acts, they are few, and `who` already
reaches them. One check per KIND of act, not one per verb.

Not decided. It is the first real design question this note leaves open.

---

## What came next

**`placing-things.md` (2026-09-01)** takes the "keep" half of this note and
answers the question it left open: what a kept thing IS to the room. The short
version, because it is the idea that unblocks the rest — **a compass is
navigation, "on the mat" is a relation, and only the first was ever rejected.**
Relations need no coordinates, no measuring and no map, so they impose none of
the spatial difficulty this note was written to avoid.

## Open, and genuinely open

- **Does a thing in a room DO something, or is being described enough?** A
  cushion that is only described is decoration. A cushion that supports an
  occupant makes capacity emerge from contents rather than being bought -- far
  more "a space", and a deep change, because `slot_count` is load-bearing in
  adoption, in breeding overflow to the den, and in `expand`.
- **Is "keep" a room having pockets, or things having somewhere to be?** The
  keep/decorate/build order suggests the latter is the first brick.
- **How does an area get an owner?** Inherited from `areas-and-neighbours.md`,
  still unanswered, and now load-bearing.
- **Per-thing approval -- how does it not become a chore?** Same argument as
  muting: a blanket switch first, per-person only as a narrowing. Six separate
  acts to close a door is not a feature, it is a chore.
- **What happens to `slot_count`?** All of this is cheap while it stays a
  number and expensive when it stops being one. Worth deciding early -- and
  worth being allowed to answer "it stays".

## What this replaces

Piece 4 of [the-next-big-pieces.md](the-next-big-pieces.md) ("Room
descriptions"), which proposed a per-type default with a per-room override, as
a text pool like any other. **Consider that item withdrawn rather than
pending.** It is not a smaller version of this. It is the label-on-a-concept
that this note exists to argue against.
