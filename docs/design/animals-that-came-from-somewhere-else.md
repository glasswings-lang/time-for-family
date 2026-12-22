# Animals that came from somewhere else

> Written 2026-09-07 with Sage. The diagnosis is theirs; the reading and the
> prose are Claude's. **Not built.** One real bug is described here and is
> still live in the repo.

> **22 Dec 2026:** the two animals described here, breistinn and labrithou, were
> taken out at the keeper's word. The rest of the page still holds.

## What exists

`C:\git-src\lifesim` grows creatures nobody designed — a whole universe from a
seed, down to what ended up alive on it. `lifesim/to_tff.py` carries one across
into TFF as a species.

It works, and it is thoughtful. It deliberately refuses to generate
`disabilities.txt`, on the grounds that disability is a thing a person decides
about a creature they know, in their own words, and generating it out of a
physics simulation would be exactly the tone-deaf move this game exists to
avoid. That is the right call and it should stay.

**Two of its animals are in this repo now**: `breistinn` and `labrithou`,
untracked, and they are why `one_reader_smoke` and `recorded_session_smoke`
fail unless the four files are moved aside.

## Sage's question, and the answer

> "how come life sim's critters don't go to tff? and how come they're so so so
> boring"

They *do* go. The pipeline works and the writing that arrives is good — better
in places than what the game ships with:

> It accepts this. That is the whole response and it is enough.

The boring is not the generator. **It is that the most interesting thing about
each animal does not survive the crossing, and the failure is quiet.**

`breistinn` arrives with five needs, and they are unlike anything shipped:

    Water deep enough to sink into and not be looked at for a while.
    Somewhere cool. It gets sluggish and cross when it is warm.
    Room to move fast in a straight line, even briefly.
    Things to notice. It goes flat and dull without them.
    Being left alone sometimes, without that meaning anything is wrong.

All five are dropped. A needs file is a STRUCTURE — a name, then labelled lines
under it — and what the generator writes is prose. TFF reads the first line as
a block *name*, finds no `runs out after:` beneath it, and (correctly, per
`species_needs_format_smoke`) refuses to invent a rate rather than storing a
junk one.

So the animal arrives with **no needs at all**. Nothing to tend, no verbs,
nothing to do for it. It stands in a room and exists. That is the boring.

The only sign is a line in `check my rules`, which is the one place a person
would have to already suspect something to go looking.

## The fix, and it is Sage's

> "how come the AI thinggy couldn't have talked to the game using the game's
> own questions? or did it and then it broke"

It never did. `to_tff.py` writes files straight into the repo — round the
back, where nothing checks them.

TFF already has a front door for exactly this: `make a species` is a
walkthrough that asks **twenty-two questions**, one at a time, in plain
language, and question ten is *what do they need looking after?* Driven
through `tff_play.command(save, text)` like any other typed line.

If the generator answered the game's own questions instead of writing files:

- a malformed need would be refused **at the moment it happened**, in the
  game's own words, instead of vanishing;
- the animal would arrive **more complete**, because the walkthrough asks about
  growth pace, breeding age, litter size, gestation, what you call the babies —
  things `to_tff.py` does not fill in at all, and where lifesim has no opinion
  the game offers its own sensible answer;
- and the generator becomes **incapable of producing something the game cannot
  take.** Not validated afterwards — impossible by construction.

That last point is why this is the better shape than teaching `to_tff.py` to
write a correct needs file. It is the same principle as the rest of the
project: there is one front door, and things that go round the back do not get
checked.

## What to do, in order

1. **Fix the two animals already here** so the suite stops needing them moved
   aside. Their needs are written; they need the structure putting round them.
   This is small and it is owed — they have been failing two smokes for a
   while.
2. **Point `to_tff.py` at the front door.** It lives in the lifesim repo, so
   that is a change over there, and it is Sage's call whether TFF should ship
   anything to help (a way to drive a walkthrough non-interactively, if the
   existing `command()` loop is not enough on its own).
3. Only then look at whether the animals are still boring. **They may not be.**
   Five needs that specific would give a keeper more to do with a breistinn
   than with most of the shipped roster.
