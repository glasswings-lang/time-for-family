# Needs, actions, and the tables that aren't tables yet

> **Who wrote this, and who it's for.** Claude wrote it, for the keeper and
> the next Claude. It is not a document the keeper authored and must never be
> handed back to the keeper as their own work. They direct the project and made the
> call that started this; the prose, the analysis and every recommendation are
> Claude's.
>
> - **Don't treat a recommendation as settled because it's written down.**
>   Confidence in Markdown is not evidence.
> - **The items marked "open decision" are the keeper's.** Writing a
>   recommendation beside one does not pre-answer it.

Written 2026-08-19, before the work, from a conversation the same night.

---

## What was actually asked for

The keeper asked for three things in one go: training mechanics; the ability to
define actions beyond -- or replacing -- petting; and the ability to add things
a species requires. All three under one condition: that they stop being locked
in code, so they can be specified without needing a model at all.

And a fourth point, about why previous attempts failed. It has been asking for
a lookup table for months and has kept being handed Python instead.

**That last point is the acceptance criterion for this whole document.** The
failure mode is not "no feature shipped." The failure mode is *shipping Python
where a table was asked for*. If the result of this work is that adding "horses
need brushing" requires a model, the work failed, however much of it got built.

---

## The wall, with the evidence

A **room type** already declares its own needs, in data, including the action
word for each one:

```json
"meters": [
  { "key": "litter", "label": "Litter",
    "verb_present": "Clean", "verb_past": "Cleaned",
    "low_word": "needs cleaning in", "empty_word": "needs cleaning now",
    "full_word": "fresh", "decay_seconds": 86400 } ]
```

Everything in that block is editable by hand tonight, no model involved. The
need has a name, a label, its own verb in both tenses, its own vocabulary for
every state it can be in, and its own rate. That is most of the shape being
asked for, already shipping, already ticking over every room in the live park
every few seconds.

> **CORRECTION, 2026-08-19, and it matters.** An earlier version of this
> paragraph said: *invent a meter called `hay` with `verb_present: "Fork"` and
> the park will understand `fork the hay`.* **That is false, and it was tested
> only after it had been written down here and repeated in a commit message.**
> The park answers *"I don't know the word 'fork' yet."*
>
> A meter's verb reaches the DISPLAY only — the room line and the confirmation
> the park says back. **The parser never learns it.** So data can declare a
> verb and the game cannot hear it, which is a wall running underneath both
> room meters and species needs, and neither of them clears it today.
>
> Left in rather than quietly edited out, because the pattern is the one this
> project keeps paying for: a confident claim in Markdown that nobody had run.
> See the `sky` room in CLAUDE.md for the same shape doing real damage.

A **species** declares twenty-seven fields. Here they are, in full:

```
name, name_plural, id, sex_label_male, sex_label_female, care_action_label,
starter_age_min_seconds, starter_age_max_seconds, starter_pairs,
breeding_age_seconds, elder_age_seconds, sex_short_female, sex_short_male,
compatible_room_types, text_directory, litter_label, litter_label_plural,
name_generation, min_babies, max_babies, breed_cooldown_seconds,
gestation_seconds, mother_dependency_seconds, affection_litter_bonus,
condition_litter_bonus, disability_chance, description
```

Every one of them is about being born, being named, being sexed, growing up, or
reproducing. The only care-related field in the list is `care_action_label` —
**a label for the single hard-coded action that exists.**

So the boundary, stated plainly:

> **A room can invent needs and the actions that meet them. An animal gets
> petting, with a nickname.**

That is why every previous conversation about training, grooming, feeding a
specific species, exercise, or enrichment ended in "that's a code change." It
genuinely was one. There was nowhere to put it.

---

## The one mechanism

The three things asked for are not three systems. They are one:

| Asked for | Is |
|---|---|
| things a species requires | a need that drains |
| actions beyond petting | the verb attached to a need |
| training | a need that **doesn't** drain |

A species gets a `needs` list shaped **exactly** like a room type's `meters`
list — same keys, same verb fields, same state words, same decay field. Then:

- *brush the horses* is a need `grooming`, `verb_present: "Brush"`,
  `decay_seconds: 43200`.
- *teach a dog to sit* is a need `sit`, `verb_present: "Practise"`,
  **`decay_seconds: 0`** — a track that only ever goes up.

The reason to reuse the meter shape rather than invent a parallel one is not
tidiness. It is that the meter machinery is the most exercised code in the
project: `apply_elapsed_time` runs it, the server heartbeat runs a second copy
of it, `refill_meter` is the engine core, `meter_decay_seconds_for` and
`room_meter_load` already handle per-entry rates and scaling by who lives
there, and `dev/meter_draw_smoke.py` already pins that the two copies agree. A
new system beside it inherits none of that and would have to re-earn all of it.

### Draft format

On a species JSON, a sibling of the existing fields:

```json
"needs": [
  { "key": "grooming",
    "label": "Grooming",
    "verb_present": "Brush",
    "verb_past": "Brushed",
    "low_word": "getting scruffy",
    "empty_word": "badly needs brushing",
    "full_word": "gleaming",
    "decay_seconds": 43200 },

  { "key": "sit",
    "label": "Sitting on command",
    "verb_present": "Practise",
    "verb_past": "Practised",
    "decay_seconds": 0,
    "stages": ["hasn't a clue", "getting it", "knows it cold"] }
]
```

Two fields are new relative to a room meter:

- **`decay_seconds: 0` means it never drains.** That single value is the whole
  of training. Recommend rejecting a negative and treating a missing value as
  "same as the park's default", exactly as room meters do.
- **`stages`** — a ladder of words for how far along it is. This should reuse
  the `how_close.txt` pattern rather than invent one: fixed tiers on the left,
  its word on the right, two-way, guarded by `dev/two_way_words_smoke.py`.
  *Open question below on where the tier words live.*

### Where the value is stored

Per creature, `cat["needs"] = {"grooming": 0.8, "sit": 0.35}`, mirroring
`room["meters"]`. Absent key means "never touched", which must read as 0
without a migration pass — old saves have no such dict and must not need one.

---

## What happens to petting

**This is the part that decides whether the work succeeded.**

Petting must become the **first entry in the new format**, not a special case
that survives beside it. If `pet` cannot be written as a need with a verb and a
decay rate, the format is not finished, and shipping it would leave two ways to
do everything, one of which silently doesn't work.

Concretely: `affection` becomes a need that every species has by default —
key `affection`, `verb_present` taken from today's `care_action_label`,
`decay_seconds` from today's global `affection_decay_seconds` setting.

The reasoning is the same as `settings.txt`, which ships one line per dial
spelt out so that the obvious move is the working move. A person opening
`cat.json` looking for "how do I change petting" must **find petting there**,
in the same shape as everything else — not discover that petting is invisible
because it's the one the code still owns.

Two consequences to plan for, both real:

- **`affection` is read in a lot of places** — the breeding gate
  (`breed_min_care`), mood words, the settled/beloved threshold, the litter
  bonus (`affection_litter_bonus`). Those keep reading it. The recommendation
  is that `cat["affection"]` stays exactly where it is on disk and the needs
  layer reads and writes *through* to it for that one key, so no save migrates
  and no consumer changes. Purity here costs more than it's worth.
- **`care` currently forks three ways** — `both` / `meters` / `affection` —
  because there are exactly two kinds of thing in the world. With needs as
  data, that fork stops being a branch and becomes a lookup: *which needs does
  this word raise.* The verb table then falls out of the data rather than being
  maintained beside it.

---

## Actions: where the words come from

The verb words must come from the same place as everything else the park
understands — `park_words/`, seeded from the data, editable, `word = off` to
remove one, translatable by turning the English off and adding your own. Two
rules from CLAUDE.md apply directly, and both have been violated before:

- **A word file must work BOTH ways.** If the park takes `brush` in, the park
  has to say "Brushed" back, from the same source. `verb_present` /
  `verb_past` in one block is what makes this automatic.
- **A verb may be more than one word.** `top up`, `muck out`, `settle down`.
  `_multiword_verb` already handles this. A need's verb must go through it, and
  its first word must not already own a line on its own.

Recommend that a species' need verbs seed into `park_words/` on load through
the existing `TOP_UP` path, so a shipped need added later reaches an existing
park by the same mechanism as every other list — append-only, respecting
`word = off` and any rewording.

---

## What else wants to be a table

This was the keeper's question, unprompted, and it is the right one. The pattern to
look for: **anywhere the game has a fixed set of kinds decided by an if-chain
in Python, that's a table it can't reach.** Found so far, roughly in order of
how much they'd unlock:

1. **Relationships.** `_relation_tier` in `tff_play.py` is six tiers in an
   if-chain: partner, friend, parent, child, sibling, close to. The *words* are
   already editable; the *set* is not. A table would let a park have
   grandparent, littermate, auntie, raised-by — or drop ones it doesn't want.
   **This is the family question from the same evening — same wall.**
2. **Life stages.** baby / adult / elder is a fixed ladder across `is_mature`,
   `is_elder`, `_stage_word`. A table of stages (name, when, what changes)
   gives per-species yearling, juvenile, senior, and lets a short-lived species
   have fewer.
3. **Who leaves, and when.** The den ships grown young to the wild; disability
   keeps them; parents never move. All hard-coded. A table here is the single
   biggest lever on whether the game deserves the word "family" — right now
   growing up and leaving are the same event.
4. **Pairing rules.** Who may pair with whom (opposite sex, mature, not
   siblings) is fixed. CLAUDE.md already flags per-species `pair_bond`
   (`life` / `season` / `none`) as the intended shape, and notes that lifelong
   monogamy for everything is misrepresentative. A table would also permit
   colonies and non-pairing species.
5. **Moods.** `_mood_word` maps condition to word; `describing.txt` owns the
   words, but the **thresholds** are code.
6. **What digging turns up.** nothing / common / uncommon / object / treasure —
   five chances in settings. A table of find-classes (name, chance, whether it
   gets described) would let a park invent a sixth.
7. **Sound cues.** `sound_cue_for` still matches on English wording for the
   positive half. CLAUDE.md documents this as a deliberate remaining case with
   its reasoning. Listed for completeness, not recommended.

Items 1–4 together are most of what was asked for across the whole evening,
including the family conversation. They are not this document's scope, but they
are the same shape, and building the needs table well is what makes them cheap.

---

## Animals looking after each other (captured 2026-08-19, not yet designed)

The keeper's idea, written down mid-conversation so it wasn't lost. Recorded here
because it arrived as a fully-formed shape and because it answers a mechanical
problem the needs work is about to have.

**The idea.** Animals groom each other. Depending on what they are and how the
species get on, that is a place to put interactions between animals that aren't
friendship — the thing a room is *doing* while you stand in it, feeding the
ambient observations rather than leaving them decorative.

**Why it is more than flavour.** It caps decay in a crowded room. A room with a
hundred cats in it is a hundred creatures' worth of grooming to keep up with,
and that is a lot — it would turn a big happy room into a chore, which is
squarely against cozy-by-default. If animals tend each other, a full room
partly looks after itself and a lone animal needs you more.

**The symmetry worth noticing.** `room_meter_load` already scales a ROOM's
meters by how many live there — more animals, faster drain. This is the
mirror image for a CREATURE's needs: more animals who can tend each other,
*slower* drain. Same input, opposite sign, and the two together mean a big room
costs more in bowls and less in brushing. That feels right and is worth
prototyping before anything more elaborate.

**Not designed. Open questions if it gets picked up:** which needs can be met
by another animal (grooming yes, training obviously not); whether it is
per-species, per-pair, or per-relationship-tier (`_relation_tier` already knows
partner / friend / parent / child / sibling); and whether it should ever reach
zero-cost, or only slow things down. **The last one is a value question, not a
mechanical one** — a room that needs you never is a room you stop visiting.

## The wall the last slice actually hits

Making needs *playable* means two things: seeing one, and raising one. The
first is small. The second turned out to be the harder half, for a reason that
was not visible until it was run:

**A verb declared in data cannot reach the parser.** Verbs come from
`tff_vocab.verb_word_map()`; a room meter's `verb_present` and a species need's
`you say:` are both just strings that get printed. So `brush` will be shown to
the player as the word for the thing, and typing it will be answered with "I
don't know the word 'brush' yet" — which is the two-way-words failure exactly:
the file says a word and the game won't hear it.

**This is not a needs problem.** It is equally true of room meters today, and
has been since meters had verbs. Fixing it once serves both, and it is the
piece that turns "needs exist" into "needs are playable":

1. collect every verb declared in data — room meter verbs across loaded room
   types, need verbs across loaded species
2. let the parser resolve them, without letting one shadow a shipped verb
3. route each to the right action on the right target
4. and the smoke that matters: **a word invented in a file is understood by the
   game**, in both directions, for a meter AND for a need

Until that lands, needs should NOT be shown to the player. Showing a need
draining with no way to raise it is worse than not showing it — it is a chore
you can watch and cannot do, which is the opposite of what this game is.

## The missing hook: something HAPPENED here (captured 2026-08-19)

Two separate ideas turned out to want the same missing piece, which usually
means it is the right piece. Written down before it evaporates; not designed.

**What is true today.** `decay_creature_needs` looks at elapsed time and
nothing else. Every draining need falls at its own rate for every room
creature, always. Nothing about a need ever depends on what is happening in
the room — only on how long it has been.

**What already exists.** Where each player is standing is in the save, per
player, as `state["_here"]` (that is how two people on one park keep their own
spot), and `decay_creature_needs` already receives `state`. So presence is not
missing information. What is missing is a **rule**.

**The two things that want it:**

1. **A need that a visit costs.** Owls are quiet things; being visited is what
   spends their quiet. Claude drafted this into a species file and described it
   in a README as though the game did it. **It does not, and the claim was
   wrong** — the same shape as the `fork the hay` correction above, on the same
   day. The draft as written is an ordinary need on an ordinary timer.
2. **Animals looking after each other** (the section above). A room where the
   creatures tend each other, so a full room partly looks after itself.

Both are "a need moved because of something in the room", not "a need moved
because time passed."

### The trap in the obvious version

Draining while a keeper is present sounds right and is wrong. **The world's
clock ticks whether or not anyone is at the keyboard** — the server heartbeat
runs every five seconds regardless. So "drains while you are in the room"
really means "drains while `_here` points at that room", and leaving the
console open in the aviary overnight would flatten the owls without a single
keystroke. **Standing somewhere is not being there.**

### The shape that dodges it

**Cost it per ACTION in the room, not per second.** Each command run in a room
nudges the relevant needs, instead of the clock doing it. Three reasons that is
better rather than merely safer:

- being away from the keyboard cannot punish you, because being away does
  nothing, by definition;
- it is closer to what the fiction means. Disturbing an owl is something you
  *do*, not somewhere you *are*;
- it needs no new state at all — the turn already knows which room it acted in.

The same hook serves the mutual-care idea from the other direction: a pass that
already knows "this happened, in this room, with these creatures present" is
the pass that can also say "and they groomed each other while you were at it."

**Open, and not for a maintainer to settle:** whether a visit should cost
anything at all (it is the first mechanic proposed here that makes a keeper's
attention a *cost* rather than a gift, which is worth thinking about twice in a
game called Time for Family); and whether mutual care should ever reach
zero-cost, or only slow things down — a room that never needs you is a room you
stop visiting.

## Open decisions — the keeper's, not a maintainer's

1. **Do a species' needs live on the species, on the room, or both?** A cat
   needs brushing wherever it is; a stable needs mucking out whoever's in it.
   The draft above puts needs on the species and leaves room meters alone,
   which keeps the two systems separate and understandable. The alternative —
   one unified need list that either a room or a species can own — is more
   elegant and harder to explain. **Recommendation: keep them separate.** Not
   a settled matter.
2. **Where do training stage words live?** Inline in the species JSON (as
   drafted), or in a `park_words/` file keyed by need? Inline keeps a species
   self-contained and shareable between modders; a word file matches how every
   other player-facing word in the game works, and is translatable in one
   place. **No recommendation — genuinely torn.**

   **Still open, and narrower than it was (2026-08-21).** Whichever way this
   goes, the words could not stay where they were: `not started` /
   `coming along` / `got it` were an if-chain in
   `tff_engine.creature_status_line`, reachable by nobody. They now live in
   `park_words/needs_words.txt` alongside the topped-up words, because
   CLAUDE.md's default for a player-choice word is a `park_words/` file and
   hard-coding is the exception needing a reason — not because this question
   was answered. The per-species half is an **addition on top**, not a
   rewrite: a need already overrides the park-wide word for the topped-up
   rungs (`when it is full: gleaming`), and the taught rungs would work the
   same way, with the file as the default underneath. Nothing here forecloses
   it.

   What is settled by that change is the *number* of rungs: three, at the
   thresholds the if-chain already used. That was left alone deliberately —
   moving where a rung begins changes what the park says about animals
   somebody is already looking after, and `how_close.txt` has five for a bond,
   so three may well be too coarse for a training track. **That's a design
   question, still open, and separate from where the words live.**
3. **Should a need be able to gate something?** e.g. "won't breed below half
   grooming", "can't be adopted until trained". Powerful, and squarely against
   *cozy by default — no debuffs*. **Recommendation: not in v1.**
4. ~~**Does the walkthrough ask about needs?**~~ **ANSWERED 2026-08-19 by
   The keeper: yes, it loops.** Its words: *"I feel like the walkthrough in the
   game itself is perfectly fine for a lot of the species creation bits."*

   So `make a critter` asks "does anything else need doing for them?" and
   keeps asking until the answer is no. `dev/species_questions_smoke.py` stays
   structural and `needs` is not exempted from it.

   Worth keeping straight, because this decision is narrower than it looks:
   **the walkthrough is the good route for MAKING a thing. It is not what
   failed this morning.** What failed was editing a thing that already
   existed -- `edit type Sunbeam Nook` said "Lovely -- changed" and the room
   standing in front of the keeper ignored the change, because a room carries its
   own copy of its meters and nothing reconciled them. A walkthrough over an existing
   object has a second job a creation walkthrough doesn't: saying what
   happened to the things already built from it. Don't read this answer as
   "the walkthrough is fine", read it as "the walkthrough is fine at
   creating."

   The JSON stays hand-editable regardless -- that's how a species gets shared
   between modders, and how a typo gets fixed without answering
   twenty-four questions again. The walkthrough is the signposted route, not
   the only one.

---

## Smoke coverage (non-negotiable — the only safety net)

Each must be **verified failing on the old code first**, per rule 1.

- A species with a custom need: the verb is understood, the need rises, and the
  park says the past-tense word back. Both directions, one assertion.
- `decay_seconds: 0` never drains across a long simulated absence, while an
  ordinary need on the same creature does. Paired positive/negative in a single
  check, per rule 4.
- **Petting still works, expressed as a need** — the migration test. A park
  saved before this change pets identically after it, with no save migration.
- A species with no `needs` block behaves exactly as it does today.
- The engine catch-up and the server heartbeat agree on need decay, mirroring
  `dev/meter_draw_smoke.py`. Two copies of a decay loop have drifted before.
- A need verb that collides with an existing verb is refused at authoring time,
  not silently shadowed — the `teach` failure shape, where a word was accepted,
  written, and could never fire.
- Cost stays linear in the creatures, not the cross-product — the bonding
  lesson (171,976 timers, a 10.3 MB save). Count calls, not seconds.

---

## Suggested order

1. `needs` read and decayed. No authoring UI, one hand-written species. Proves
   the machinery.
2. Petting migrated into the format. **The gate** — if this comes out ugly,
   stop and change the format.
3. Verbs seeded into `park_words/`, and the `care` fork replaced by the lookup.
4. `decay_seconds: 0` plus stages — training, which by then is nearly free.
5. Authoring: the walkthrough question, and `edit <critter> needs`.

Steps 1–2 are the risk. Everything after is addition.
