# What a moment can do

> **Queued, not built.** Written 2026-09-07 at Sage's request: the effecting
> half of a moment is held on paper until the structure under it is done.
> Claude wrote the prose; the design calls quoted here are Sage's. Nothing in
> this file is a promise about when.

`moments.txt` can currently notice and speak. This is the other half.

    Turning it on
    when: you say turn on the pointer
    do: set on
    say: Click. A red dot appears on the wall.

    Delighted
    when: someone they know is here
    do: playfulness up
    say: [name] perks right up.

The second one is the thing the keeper actually asked for: **a feeling the
park GIVES a creature**, rather than one you tend. A need you look after is
already writable today; a mood that arises from what is happening is not.

## The engine has no opinion about what a `do` does

Settled 2026-09-07 (`fe5ad47`) and not to be reopened:

> "opening the door to punishment is something to worry about on the design
> side; the game itself, the engin, is neutral there"

So there is no allow-list of kind effects. Cozy-by-default is enforced in the
content and in the conversation about it. **Do not propose a mechanism-level
safety rail again.**

What the engine still refuses is a different category and is not about values:
things that would BREAK a park. That is the rest of this note.

## Loops: the answer is not the one I reached for first

The first proposal here was: run the moments, and if a change makes more
moments want to fire, go round again, up to some cap, then stop and name the
two that are fighting. Sage stopped it:

> "We should look up how this is usually handled, I have a feeling we're going
> down a very vibecoded path atm"

That was right. There are two established answers and neither is a cap.

**Refraction.** In production rule systems, a rule does not fire twice on the
same data; it fires again only when the data actually changes state. That is
the standard defence against runaway forward chaining, and **TFF already has
it** — `speak_once` is refraction, built on 2026-09-07 without knowing the
name for it.

**Double buffering.** The game-engine answer to the same problem: every rule
reads a SNAPSHOT of the world, and writes land in a separate buffer applied at
the end of the tick. No moment can see another moment's change during the same
pass, so a cascade has nowhere to happen. It is not detected; it is
impossible.

The difference matters: a cap detects a mess and apologises. A snapshot makes
the mess unreachable. It also removes order-dependence — two moments touching
the same thing see the same world, so the order they sit in the file stops
mattering, which is exactly the kind of invisible rule a non-coder should
never have to learn.

**So: one pass, everyone reads the same snapshot, changes land together at the
end. No iteration cap, no engine naming and shaming.**

## And the loop example was a modelling mistake, not an engine one

The example used to argue for a cap was two moments fighting over one number
(`playfulness` filled by one, emptied by the other). Sage:

> "you can break the feedback loop by making a third happen at the juncture.
> Cat plays? cat gets warn out? warn out doesn't mean play is empty. or that
> the cat is sad, for that matter. You can play, be happy, then get tired from
> the play too, and sleep."

The see-saw only existed because one number was doing two jobs — *wants to
play* and *has energy*. Separate them and playing fills one while draining the
other, and sleeping fills that one back. **That is a cycle in time, not a
feedback loop.** Nothing fights, and nothing needs refusing.

Worth carrying beyond this feature: when two rules appear to fight over a
value, suspect the value before the rule engine.

## What a `do` should be able to name

Same generosity rule as a `when`: every name is a promise, and adding one
later is easy while discovering a missing one when no Claude is around is the
whole fear this arc exists to answer.

- **set / clear a state on a thing** — `set on`, `clear on`, `change type to
  brass`. All three already exist (`set_thing_state` / `clear_thing_state`),
  and this is the laser pointer from `files-all-the-way-down.md`.
- **move a measure** — `playfulness up`, `sunning down`. Needs a decision
  about by how much; a named step (`a little` / `a lot`) reads better than a
  number and keeps the file free of tuning.
- **set a mark** — so one moment can leave a note another moment reads. This
  is powerful and probably where the first real surprise lives; consider it
  carefully rather than shipping it because it is easy.

## What is missing underneath, found the same day

Both found by Sage from the outside, by noticing what was not there:

- **The park has no time of day at all.** Nothing knows whether it is morning.
  A `when: it is evening` was promised in an earlier list and could not have
  worked. There is a live consequence: `ambient.txt` ships "A quiet
  afternoon.", which the park will say at three in the morning. Easy to fix
  and it fits the design — all time here is real time, so morning simply means
  morning where the keeper is; no game-day system, which is forbidden anyway.
- **Nothing sleeps.** No creature has ever slept; the only "asleep" in the
  codebase is a docstring about the PLAYER being away. So an animal's day has
  no shape — they simply are, evenly, forever. Tired is its own thing, not low
  playfulness and not sadness, and it is what gives a day a shape: play, tire,
  sleep, wake.

**Order:** time of day first (small, and it makes sleep meaningful when it
arrives — sleeping at noon should read differently from sleeping at
midnight), then sleep, then this note.

## One standing instruction

The keeper is not playing the park until this arc is finished — *"otherwise
the unfinished edges would stand out"*. So the verification is entirely the
maintainer's: play it, run it, read whole replies. Do not hand them something
to try out, and do not ask them to confirm anything works.
