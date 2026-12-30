# Life stages an animal's own file decides

**The keeper's design, 28 Dec 2026. Built the same day, on the branch
`life-stages`; `dev/life_stages_smoke.py` holds every row below.** In its words: "proper life stages ... that way nothing of a life stage gets coded in,
you can have an arbitrary number, and it's just... kind of a lifecycle loop."

## Before

Every animal had exactly baby, adult and elder, fixed in code. The lengths could
be changed; the stages couldn't be added to, renamed or gone round again. The code
asked two questions, "is it grown" (`is_mature`) and "is it old" (`is_elder`,
`is_too_old_to_breed`), in about forty places. Those are what changed.

## The shape

Each animal has a list of stages. For each one, asked one at a time:

- What's it called?
- How long does it last?
- Can they have babies in it?
- Do they still need their mother in it?
- What next: another stage, back to an earlier one, stay like this, or leave
  for the wild?
- Only if it goes back: **is it the same one, or somebody new?** The keeper:
  "Feels like a species-dependent thing to me, if it loops like that at all."
  The same one keeps its name, family and what it is to you.

A stage may have needs of its own (Claude's idea, put to the keeper, not
argued with): a caterpillar wants leaves, a moth wants nectar.

What the player types comes from the list: "look caterpillars".

## Each animal remembers its stage; it is never worked out from age

Otherwise adding a stage would move everybody, and an old cat could wake up a
teenager. An animal holds which stage it's in (by a key that doesn't change
when the stage is renamed) and since when. The list only says where it goes NEXT.
**Nobody is ever sent backwards by a change to the list.**

| The change | What happens to the ones already here |
| --- | --- |
| A stage added after where they are | They reach it when they're ready |
| A stage added before where they are | Nothing; only later babies go through it |
| One added after a stage that was the last | They may go on to it; their time in the old last stage counts from the day it was added, so they don't all go at once |
| A stage renamed | It's the same stage |
| A stage taken away | Anyone in it goes on to the next |
| A length changed | Anyone past it goes on, one stage at a time |

- Moving into a stage without babies while expecting: the babies still come.
- Time away: every stage is gone through in order, told in one short summary.
- No stage can have babies: say so when it's made, and to `breed`.
- A new stage makes a life longer. It takes no time from the others.
- A loop where nobody ever spends any time must be refused.

## Getting there

- The three stages every animal has now become its starting list, with the same
  lengths, so nothing changes until somebody edits one. Every animal in the
  keeper's park must land in the stage it's in today: check that on a copy,
  all of them, before and after.
- On its own branch. The keeper's park doesn't move to it until it says so.
- The size check is at its limit, so the old questions have to come OUT as this
  goes in, not sit beside it.

## Tucked away, 29 Dec 2026

The keeper, having given the birds an egg: "You can't pet an egg. We don't have a
post-inside mom, pre-ready for the world state where they can linger." And, of the
answer: "that'd open the world for plants as well."

So a stage can be tucked away. They wait where unborn babies wait (`expecting`, with
the stage's key in `tucked`), which is why nothing can pet or move them. An egg gives
up its place in the queue to nobody: it waits until there's a room. Somebody with a
name goes in and comes out as themselves (`known`). A stage nobody would ever come
out of isn't tucked away at all. `dev/tucked_away_smoke.py` plays all of it.
