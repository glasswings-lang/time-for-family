# What a file can say, and the one thing none of them can

> **Who wrote this, and who it's for.** Claude wrote it, for the next Claude,
> out of a conversation on 2026-09-01. The question is the keeper's, the
> answer was found by going and looking, and the constraint at the end is
> theirs and is not negotiable.
>
> **Nothing here is built.** This is a diagnosis, not a plan.

---

## The question

> "What other stuff inside TFF can be handled, linguistically, like this? I'm
> not saying someone would have to design the entire game like hearthkeep, but
> I do think we could stand to borrow a little more from that approach. OK,
> mechanics require AI help, or a coder (which we don't have, due to said AI
> help being involved from the start). **Why? What thing, taken for granted, is
> lying underneath that? Because wherever it is, it ain't in our head.**"

---

## The answer, in one sentence

**Every file in TFF can NAME a thing or set a DIAL on it. Not one of them can
say "when X, then Y."**

That is the whole of it. There is no punishment hidden anywhere, no missing
subsystem, no bad decision to point at. There is an entire grammatical mood
that the game has never had, and because it has never had it, nobody has missed
it by name.

---

## The evidence, side by side

Hearthkeep, `content/hunger.txt` — an entire mechanic, as content:

    ***event***
    name: Hunger
    probability weight: 30

    ***trigger conditions***
    nutrition at least 1
    world allows hunger
    ***end trigger conditions***

    ***outcome***
    narrative: [spark-name] feels [spark-possessive] stomach growl.
    ***effects***
    change [spark-name] nutrition -3
    ***end effects***
    ***end outcome***
    ***end event***

Its engine is 7,454 lines and does not know what hunger IS.

TFF, `species/bird/needs.txt` — the most powerful file this game has:

    Song
    you say: sing to
    they say: sang to
    when it is full: in full voice
    when it is low: humming to itself
    when it is empty: quiet
    runs out after: 1 day

You can invent a need. You can name the verb that fills it, the words for every
level, and how fast it drains. **You cannot say what happens when it empties.**
The file has no sentence for that, and neither does any other file in the park.

Go through them and the pattern does not break once:

| file | what it can do | what it cannot |
|---|---|---|
| `describing.txt` | rename a stage, a mood, a sex | make a mood *do* anything |
| `how_close.txt` | rename a closeness tier | say what happens at one |
| `phrasings.txt` | route a sentence to a verb that exists | make a new verb |
| `relations.txt` | name a spot a thing can sit in | make sitting there matter |
| `family.txt` | say who counts as too close to breed | say what being kin *does* |
| `needs.txt` | add a need, its words, its rate | say what an empty one causes |
| `actions.txt` | teach a word for an existing action | teach an action |

Every one is **vocabulary or dials**. None is **causation**.

---

## Why nobody has seen it

Because it is written down as a virtue, at the top of `CLAUDE.md`, and it reads
as obviously correct:

> **Words are the keeper's; rules are code.**

That rule is RIGHT, for naming. It is the reason this game is more editable
than almost anything comparable. And it has been silently extended from *what a
thing is called* to *what is able to happen at all* — which nobody chose, argued
for, or wrote down. It came along for the ride, because both halves sound like
"rules".

So: adding a NEED is adding another instance of a mechanic that already exists
(a number drains, you top it up, the words change at thresholds). Adding a
MECHANIC means writing a new kind of happening, and the only place a new kind of
happening can be written is a `.py` file.

**That is why mechanics need a coder.** Not complexity. Not scale. There is no
grammar for it outside Python, and the keeper cannot write Python.

The keeper's own summary, and it is the sharpest line in this document:

> "You can't even say directions exist right now."

That was said about relations, which are now a file — but the general form is
the point. Adding a whole CATEGORY OF FACT to this world requires a programmer,
every time, forever.

---

## The constraint, which changes what this may become

> "I don't want there to be *punishments* exactly — this is a cozy game."

**This must not become a consequence engine, and that is not a small caveat --
it is the design.** Hearthkeep's shape is condition → effect, and the obvious
first thing anybody builds with condition → effect is "you neglected them, so
something bad happens". TFF has no failure states on purpose:

- meters at 30% gate breeding and nothing else -- *"that's the only place
  neglect changes anything, and it stops rather than punishes"*;
- disability is never a penalty, in any circumstance;
- nobody starves, nobody is lost by not logging in.

So the useful primitive here is **not** "effects on numbers". It is closer to:

**when the world is in some state, the park has something to SAY about it.**

An empty sunning need does not hurt a cat. It means the cat is in shade, and
the park could tell you that in a sentence you wrote -- unprompted, at the right
moment, because a file said when. That is expressive causation, and it is
almost entirely additive: the worst a wrong rule can do is say something at the
wrong time.

The park already does exactly this, in code, in two places: ambient
observations (*"Luna leans against Cinders"*) and the while-you-were-away news.
**Both are hardcoded triggers with editable words.** They are the shape this
wants, built the wrong way round.

---

## What TFF already has, and it is more than it looks

1. **A heartbeat.** The world ticks whether or not anybody is typing, and
   `tff_play_news` already assembles what to say about what changed.
2. **One reader for rule files** (`tff_rules`), already parsing block-shaped
   content with labelled fields — the same shape hearthkeep's events use.
3. **Needs that are already data**: named, per species, with levels and
   thresholds and words for each. A condition like *"sunning is empty"* is
   expressible against things that already exist.
4. **Every sentence already keyed and rewordable** through `_say` and
   `announcements.txt`. The narrative half is solved.
5. **A ladders mechanism** (`tff_rules.ladder_key`) that already turns a number
   into a named tier from a file. That is one half of a condition language.

The missing piece is narrow: a file that pairs a **when** with a **say**.

---

## The smallest version that would prove it

Not a plan, a shape. One new content file, no new subsystems:

    ***moment***
    name: Sunbathing
    when: cat sunning is full
    where: a room
    say: [name] is stretched out in the warm, entirely done with the day.
    at most: once an hour
    ***end moment***

- **`when`** is a condition over things that are already named data: a need at
  a level, a life stage, a bond tier, a room meter, who is in a room with whom.
- **`say`** is a line, with the same placeholders `announcements.txt` already
  uses.
- **`at most`** is the NVDA rule made authorable: aggregation and rate limits
  are already required of every announcement, so they belong in the file rather
  than being re-implemented per feature.
- **No effects section, deliberately.** Not in the first version, maybe not
  ever. If effects arrive, they should be things like *a mood word*, not
  numbers going down.

If that file existed, the keeper could add a moment to the game without anyone
writing Python — and the ambient lines and the away-report could eventually be
rewritten AS moments, which would make the feature pay for itself by deleting
code rather than adding it.

---

## Open, and genuinely the keeper's

- **Should a `when` ever change anything, or only ever speak?** Speaking alone
  is safe, additive, and cozy by construction. Changing things is where the
  power is and where the punishments would sneak in.
- **Does this replace ambient and the news, or sit beside them?** Replacing is
  the honest test of the idea and the bigger job.
- **What can a condition see?** Every name a condition can use is a promise
  that name will keep existing. That is the part to be conservative about.

## The warning worth carrying

The reason this went unnoticed for so long is that **the principle protecting
the keeper's words was quietly load-bearing for something else.** When a rule in
this project sounds obviously right, check what else has been filed under it.
"Words are yours, rules are code" is a good rule that has been doing a second
job nobody asked it to do.

---

## The other half: the parser underneath

Written 2026-09-01 in the same conversation, because it is the same problem
seen from the other side and it should not be rediscovered separately.

**The parser is patch on patch, and that is measured, not suspected.**
`dev/raw_phrase_smoke.py` has held at **10** verbs that keep a private opinion
about what a word means, for as long as it has existed. Every parser fault
found on 2026-09-01 came out of that layer:

- `phrasings.txt` has TWO readers with different syntaxes, one running first
  and eating the other's lines;
- `_phrase_check` had three broken kinds -- one that could never say yes, two
  that could never say no;
- `_resolve_gift_item` matched substrings, so "the" matched "weathered
  postcard", and it fought the slot matcher's own probing;
- the placement splitter has to offer EVERY possible split and test each one
  against the resolvers, because guessing from the words is unreliable.

That last one is worth staring at. It works, and it is a patch: it exists
because the layer beneath it cannot be trusted to say what a word is. A parser
whose answer is "try everything and see what sticks" is telling you something
about the parser.

**The sorting did not fix this.** Thirteen modules made the shape visible --
one file became twenty, and `tff_play_frontdoor` now holds the whole
before-any-verb-sees-it layer in one place, which is the first time it has been
possible to read it end to end. But visible is not fixed. The private opinions
are still ten.

**This is the same disease as the one above, one floor down.** Up there: the
set of things that can HAPPEN is fixed in code. Down here: the set of things a
word can MEAN is decided seventeen different ways by seventeen verbs, instead
of once. Both are "the general mechanism was never built, so every case got its
own special handling".

---

## How the keeper's hunches should be treated, which is not as gospel

This matters and gets it wrong in both directions.

The keeper does not read code. Their reports are **symptoms, not diagnoses**,
and they have said as much. Some have been exactly right and cheap to verify
("the docs are several versions of lag" -- 69 smokes missing). Some have sent
previous sessions in wrong directions, and nobody involved could see why at the
time. Both of those are normal, and the difference between them is never
visible from the wording.

So: **a hunch is a place to go and measure, never a conclusion to implement.**
The failures recorded in this repo are all the same shape in the end -- a
confident sentence that nobody ran. It does not matter whose sentence it was.

The corresponding failure is flattering the hunch instead of testing it, which
wastes the one thing the keeper cannot supply: verification. Answer the
question, show the measurement, and say plainly when the hunch was wrong.
