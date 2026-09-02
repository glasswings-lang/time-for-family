# Sorting the marbles

> **Who wrote this, and who it's for.** Claude wrote it, for the next Claude.
> The keeper directs the project, makes the decisions, plays the game and reports
> what hurts; the prose and every recommendation below are Claude's. Where
> something is theirs it is quoted and marked as a quote.
>
> **Don't treat a recommendation here as settled because it's written down.**
> This project has been bitten repeatedly by design docs asserting things
> nobody had run — `fork the hay` and the `sky` room are both recorded
> elsewhere. Where something below was MEASURED it says so and gives the
> number. Where it is an opinion it says that too.

Written 2026-08-24, at the end of a long session, because context ran out
rather than because the work did.

---

## The brief, in their words

Two quotes carry the whole thing. The first, when they were not happy with the
direction:

> *"I need as much of this game as possible to live outside of code so that I
> can do things like add needs and add relationships and preferably even add
> new mechanics... I think we've leaned way too hard on Python. That's why
> everything is still fucking huge."*

And the second, the morning after, which narrows it usefully:

> *"if I can't completely non-code-ify this thing, that's *fine*... But at the
> very least it needs to be not a spralling mess"*

Then, unprompted and better than any design note had managed, the diagnosis:

> *"I feel like right now, we're dealing with a bunch of marble buckets. And
> instead of having marbles of a specific type sorted into each bucket so that
> they're easier to find, and then we can just pull from whatever bucket,
> they're all just kinda mixed up in one, and it's a mess. And then we've got
> this other bucket simply because, oh, well, the first bucket we were using
> overflowed. But why not go out to the store and get other containers for
> each type of marble?"*

**They are describing modularity and they are right.** Both previous splits of
`tff_play.py` were overflow-driven: it crossed 12,422 lines, so 149 names went
into `tff_play_core` — which is not a type of marble, it is the BOTTOM of every
bucket tipped into one new bucket — and later the four walkthroughs went into
`tff_play_authoring`. Neither split asked what KIND of thing anything was.

---

## What was done, and the honest arithmetic

Seven commits. Each is green on all 118 smokes with the real `user_data`
verified untouched.

| | what | lines |
|---|---|---|
| `ae33cdb` | petting became a need like any other | — |
| `34291c7` | the `care` fork de-duplicated (5 copies → 1) | — |
| `c9c607a` | family became a table | — |
| `57aa8bb` | family became six words and one rule | — |
| `d1cbe3b` | **one reader** for every rule file, + `check my rules` | **+237** |
| `84759f2` | **ladders**: where a word starts is a number in a file | **+209** |
| `95fd48e` | **the turn** moved into its own module | −64 |

**THE CODE DID NOT SHRINK, and this must not be quietly dropped.** Twice I told
their a step would reduce the line count and twice it did not. The rules work
trades a small `if`-chain for a table plus a file plus a reader, and the table
is bigger than the chain. What it buys is *editability*, not brevity.

**The sprawl and the line count are two different problems and I conflated them
for two days.** The line count lives in `tff_play.py` — 12,593 lines of VERBS.
None of the rules work touches it. The bucket-sorting is the work that moves
that number, and it had barely started when context ran out.

---

## Where the refactor stands

`tff_play_turn.py` is out: the park as loaded for one turn, and the bookkeeping
about when to write it back. **This one had to be first**, and the reason is
the useful part:

`tff_play_core`'s own header said loading, saving, the turn machinery and the
front door *"cannot be separated from each other without changing behaviour
rather than moving code."* That is TRUE and it is the wrong conclusion. They do
not need separating from each other — they are one kind of marble and they
travel together, **downwards**, underneath the verbs. Every earlier attempt
lifted verbs out and left these ABOVE them, so every verb reached back up, and
that is the tangle.

Verified by reading before writing: `_load` and `_save` call `tff_engine` and
`_ensure_content` and **nothing else**. They never call a verb.

**The buckets still to come**, measured by walking the syntax tree (the sizes
are real; the groupings are a judgement):

```
care / needs        34 functions   1,330 lines
looking             23               927
moving / going      21               951
breeding            13               707
building rooms      11               688
naming              10               441
rooms and areas      —               ~400
working out who you meant  —         ~350
```

Plus a residue of catalogs, settings, sound and help. The dispatcher
(`command` + `_run_command`, ~670 lines) stays in `tff_play.py` and imports the
rest.

**Do care first** — biggest, and the most-touched by feature work.

---

## PROGRESS, 2026-08-26 — and a correction to the section above

Two more buckets are out. `tff_play.py`: **12,593 → 11,150 lines.**

| bucket | what kind of marble | lines |
|---|---|---|
| `tff_play_where.py` | where you're standing, and what you were mid-way through | 307 |
| `tff_play_who.py` | working out who — or what — you meant | 1,273 |

**The "do care first" recommendation above was WRONG, and it is a useful kind
of wrong.** It was made on SIZE (care is the biggest bucket, and the most
touched by feature work). Size is not the ordering. Dependency is. Measured
before anything moved: `care` reaches up into "where you are" four times, and
into the resolvers a dozen more. Lifting it first would have left every one of
those reaches pointing back UP into `tff_play` — which is precisely what both
earlier splits did, and the reason the file is tangled rather than merely
large.

The evidence, in one number: before `tff_play_where` came out, the resolver
group reached back up into `tff_play` **nine** times. Afterwards, **zero**.
Nothing about the resolvers changed. **Measure the reaches before choosing what
to cut**, every time; the answer is cheap to get and it was not the obvious one.

### What "sort by type" actually bought, concretely

The meter resolvers (`_near_meters`, `_did_you_mean_meter`,
`_resolve_meter_target`, `_room_meter_aliases`) lived with `care`, because
`care` is what asks them. They are not care. "Which meter did you mean" is the
same question as "which cat did you mean" wearing a different hat, and it now
lives in one place with every other form of that question. This is the exact
scattering that once let a single name-matching fault exist in three separate
copies, where fixing two looked identical to fixing all three.

Same test decided every shared helper: **a word-file reader used only by the
resolvers travelled WITH them; one wanted by more than one bucket went DOWN to
`tff_play_core`.** Eight went down. A marble two buckets both need belongs
underneath both of them, not in whichever one happened to ask first.

### The new guard

`dev/buckets_smoke.py` — *a marble stays in its bucket*. This is what makes the
sorting STAY sorted, and without it the whole exercise decays: Python resolves
a function's globals when it RUNS, so a lower module can refer to a name that
only exists because something above injected it, and it works fine until
somebody imports it alone. The smoke checks each lower module imports on its
own, never imports `tff_play`, has every global it touches resolvable at home
(read off the bytecode, so nested scopes can't produce phantom misses), and
imports only downwards.

It caught three real things in its first two runs, which is the argument for
it: `tff_rules` was listed at the TOP of the stack when it is the floor (it
imports `difflib` and `re` and nothing else in the project); two deliberate
cycle-dodging imports were passing unremarked and now have to be written down
with a reason; and `lonely_absence_smoke` caught one of ITS OWN checks that
silence would have satisfied — "tff_play isn't loaded" is equally true when
nothing loaded at all.

### What is left

```
care / needs        ~867 lines   (16 reaches up; 12 of them into tff_play_who,
                                  which is now below it — so nearly free)
looking              ~927
moving / going       ~951
breeding             ~707
building rooms       ~688
naming               ~441
```

**Care is next, and now it is genuinely next** — the two things it stood on are
underneath it.

---

## PROGRESS, 2026-08-31 — where the marbles actually are

Care, breeding and naming came out in `f9e5242` and `12f9b47`, and a small
`describe` bucket with them. So the list directly above is now stale, and this
section is the current one. Counted today with `wc -l`, not remembered:

| bucket | lines |
|---|---|
| `tff_play_describe.py` | 139 |
| `tff_play_turn.py` | 294 |
| `tff_play_where.py` | 343 |
| `tff_play_name.py` | 551 |
| `tff_play_breed.py` | 608 |
| `tff_play_care.py` | 1,055 |
| `tff_play_who.py` | 1,520 |
| `tff_play_core.py` | 3,494 |
| **`tff_play.py`** | **8,922** |

**12,593 → 8,922.** Two thirds of the sorting is done.

### What is left, and the honest state of the estimate

```
looking             ~927
moving / going      ~951
building rooms      ~688
```

Those three numbers are inherited from the 2026-08-26 walk of the syntax tree.
**They have not been re-measured since care, breeding and naming came out**,
and they are the last thing anyone should pick a bucket on anyway.

**Do not choose the next bucket by size.** That mistake is recorded twice above
and it cost a whole ordering. The rule that replaced it: measure how many times
each candidate reaches UP into `tff_play`, and cut the one that reaches least.
Before `tff_play_where` came out the resolvers reached up nine times; after,
zero, with nothing about the resolvers changed.

### DONE 2026-08-31: settings, looking and going. tff_play.py 8,111 -> 5,368.

The sorting named in this document is finished. Three more buckets, plus a
layer of shared machinery sent down underneath them.

**Down first, because everything else was standing on it.** Paging
(`_paginate`, `_advance_page`, `_view_remainder` and the page-session pair)
went into `tff_play_where` -- five callers across two buckets, and that module
is already "where you're standing, and what you were mid-way through", which a
list you are halfway down simply IS. `_session_words` + its cache,
`_relation_tier`, `_disabled_verbs` and `_view_lead_noise` went to
`tff_play_core`. `_get_edit_session` / `_set_edit_session` came DOWN out of
`tff_play_authoring` into `tff_play_where`, because settings wanted them too.

`_SESSION_CACHE` and `_SESSION_DEFAULTS` moved but are deliberately NOT
exported: `_session_words` rebinds the second on first use, and a star-import
would hand every module above a copy frozen at `None` -- the shelf-fork this
codebase forbids. Both of their users moved together, so nothing upstairs reads
them any more.

**`tff_play_settings.py` (410 lines)** -- found the way catalogs was, by a
marble that would not come cleanly. `_settings_overview` is a view and belonged
with looking, but it dragged `_setting_label` and `_setting_value_words` behind
it. **Twice in one session, a function that pulls two strangers with it turned
out to be the handle of a bucket nobody had named.** Worth treating as a rule.

**`tff_play_looking.py` (1,382 lines)** -- the big one, and it went LAST.

    19 reaches   in the morning
    14           after catalogs came out
     7           after paging and the shared helpers went down
     0           after settings came out

**Zero, without a single line of looking itself being touched.** Doing it first
-- which is what its size says, and what the original table in this document
invites -- would have been the worst available order.

**`tff_play_going.py` (1,057 lines)** -- 6 reaches in the morning, four of them
looking's, and **1** by the time it moved. It got cheaper by waiting.

### The one lesson, and it was learned four times in a day

**The tangle is never in the big thing. It is in what the big thing stands on.**
Before lifting a large bucket, look for a small clean one hiding in its
dependencies -- catalogs (0 reaches), paging, and settings were all invisible
until something bigger was measured against them, and each one made the next
job cheaper.

Corollary, and the cheaper test: **if lifting one function pulls two strangers
with it, stop and ask what the three of them are.** That found catalogs and it
found settings.

### What is still in tff_play.py, and what of it is deliberate

The dispatcher (`_run_command`, `command`, `_command_body`, ~730 lines) stays,
as this document has always said. Beside it: the while-you-were-away news and
its feed lines, `adopt`, `dig`, `give`, `let_live`, the teaching and help verbs,
sound, and the three area matchers the dispatcher alone calls. Those are the
residue the original plan named and never grouped. **They were then MEASURED,
2026-08-31, and "residue" is the wrong word for most of them.**

| candidate bucket | fns | lines | reaches up into what is left |
|---|---|---|---|
| ~~**the while-you-were-away news**~~ **DONE** | 13 | 614 | **0** |
| **switches** (`mute`, on/off targets) | 3 | 93 | **0** |
| **the front door** (spellings, phrasings, politeness, multi-word verbs) | 13 | 381 | 2 |
| **teaching words** (`teach`, `forget`, `my words`, verb suggestions) | 19 | 570 | 6 |
| **answering** (did-you-mean, retries, pending questions) | 7 | 276 | 7 |
| the dispatcher -- STAYS | 7 | 874 | 35 |
| still ungrouped (`adopt`, `dig`, `give`, `let_live`, `check_rules`, ...) | 35 | 955 | -- |

**The news bucket is 614 lines and reaches up for nothing.** It is larger than
three of the buckets lifted that day and cleaner than any of them was at the
start. `switches` is 93 lines and also zero. Both were ready to lift with no
preparation at all.

**`tff_play_news.py` came out the same night, 5,368 -> 4,745.** Zero
preparation needed, exactly as measured. Two things worth keeping from it:

- **The recorded session could not have caught a fault in it.** `_away_report`
  refuses to say anything until `_AWAY_REPORT_MIN_SECONDS` (600) have passed,
  and the recorded session advances its fixed clock by ONE SECOND per turn --
  so those 614 lines never run there at all, and 87 green replies would have
  meant nothing about them. Verified instead by jumping the clock 700s, 4,000s,
  90,000s, 400,000s and 900,000s and diffing whole replies against the pre-move
  code. The news fired three times, including the aggregation cap
  (*"...Olive, Rocky, and 2 more"*), and was byte-identical. **Before trusting
  the recorded session on a bucket, check the bucket can actually RUN inside
  it.**
- `format_announcement` was first qualified to `tff_engine.format_announcement`
  and that resolved, because the engine imports it. It is DEFINED in
  `tff_announcements`. Both point at the same object; only one says where it
  lives. Repointed at the owner -- an incidental re-export is a fine thing to
  call and a poor thing to depend on.

The dispatcher's 35 reaches are CORRECT and must not be "fixed": reaching into
every bucket is what a dispatcher is for. It is the one thing in this file that
is supposed to look tangled.

**The groupings above are a judgement, and the reach counts follow from the
judgement.** Re-run the measurement before acting on it -- and expect the
numbers to FALL as each one comes out, because that happened four times in a
row on the day they were taken.

### The chore that bites after EVERY move, four times running

**Moving a module-level constant breaks `dev/vocab_surfacing_smoke.py`, and it
will not be the thing you are thinking about.** That smoke keeps a registry
keyed `file.py:NAME`, so a constant that changes file shows up twice -- once as
an unregistered sighting in its new home, once as a ghost in its old one. It
caught `_SESSION_CACHE`, then `_NEWS_KEYS`, then `_HERE_IS_A_DESTINATION` /
`_HERE_IS_A_SCOPE` / `at|from|in`, then `_POLITENESS_CACHE` /
`_QUESTIONS_CACHE`. Every single one was bookkeeping and every single one was a
red suite.

**Do it as part of the move, not after the suite tells you.** Before cutting,
`grep` the registry for every constant travelling with the bucket and repoint
it in the same commit. The smoke is right to complain -- its own docstring warns
that "a code SPLIT is the sneakiest way" to hide vocabulary debt, and that is
exactly the hole it is watching.

### How all four were verified

`dev/buckets_smoke.py` after each move, the 87-turn recorded session after each
move (word-for-word every time), and each bucket's own verbs played directly
against the pre-move code and diffed. **Every one of those play comparisons was
checked for being SUBSTANTIVE before being believed** -- the first attempt at
the building one returned IDENTICAL across nineteen turns that were all "there's
no room called that", because the test park had no materials. Two matching piles
of refusals prove nothing. `dig 400` and a retrying build helper, as
`dev/empty_rooms_smoke.py` does it, fixed that.

`dev/vocab_surfacing_smoke.py` caught the one real slip: `_SESSION_CACHE` was
registered against `tff_play.py` and had moved to `tff_play_core.py`. Its own
docstring warns that "a code SPLIT is the sneakiest way" to hide vocabulary
debt, and it was right to.


### DONE 2026-08-31: catalogs came out too. 8,350 -> 8,111.

`tff_play_catalogs.py` -- 8 functions and one constant, 238 lines of body:
species, room types, meters, the letter-by-letter browser, and `_CATALOG_MAX`.

**Zero reaches up, before any preparation at all.** The cleanest bucket lifted
so far, and it was not on anybody's list -- the original size table names
looking, going and building, and no catalogs at all.

**It was found by nearly losing one of its marbles.** `_room_types_catalog`
went into the first draft of `tff_play_build` because it lists kinds of ROOM.
Taking it back out (it shares `_CATALOG_MAX` with three others) raised the
question of what those three were, and the answer was a bucket nobody had
named. **A constant that looks shared is worth a second look: it may be one
bucket's own marble, sitting in a bucket that does not exist yet.** All four of
`_CATALOG_MAX`'s users came here, so it travelled with them rather than going
down to `tff_play_core`.

**And it halved the next one.** Measured before and after:

    looking, with catalogs still in tff_play      14 reaches up
    looking, once catalogs were out                7

Which is the same lesson as building, one layer down: **the tangle is not in
the big thing, it is in what the big thing stands on.** Anyone about to lift a
large bucket should first ask whether a small clean one is hiding inside its
dependencies -- that is now twice in one session.

Verified the same way: recorded session word-for-word (it covers `species` and
`meters`), plus the commands it does NOT cover -- `list room types`,
`what can i build`, the letter browser, `list meters` -- played against old code
and new and diffed. Byte-identical, and checked to be substantive output rather
than a matching pair of refusals.


### DONE 2026-08-31: building came out. tff_play.py 8,922 -> 8,350.

`tff_play_build.py` -- 667 lines, nine functions: `build`, `expand`, `shrink`,
`_parse_build`, `_expand_with_collectible`, `_expand_every_room`,
`_pick_collectible`, `_collectible_choices`, `_spent_summary`.

Two helpers went DOWN into `tff_play_core` rather than across:
`_load_amount_words` and `_load_paying_words`. `expand` wants them, but so does
`_parse_count_suffix`, which is not building -- so they belong under both.
Same test that sent eight down when `tff_play_who` came out.

`_room_types_catalog` was in the first draft of the bucket and was taken back
out. It lists KINDS of room, which looks like building, but it is a CATALOG:
it shares `_CATALOG_MAX` with `_species_catalog`, `_meter_kinds_catalog` and
`_loaded_species_list`, and bringing it would have dragged that constant across
for one of its four users. That is how a bucket ends up holding somebody else's
marbles again. **Catalogs are their own bucket, still unsorted.**

Thirteen engine calls were qualified to `tff_engine.x` on the way, matching what
every other bucket does -- `tff_play` had them bound by name from a big
`from tff_engine import (...)`, which is the thing CLAUDE.md warns against.

**How it was verified, and the check that nearly didn't count.** The recorded
session passed word-for-word, but it only types `build` twice and `expand` once
-- it never touches `shrink`, `expand ... using treasure`, or `expand all`. So
those were played directly against old code and new and diffed. **The first run
of that comparison was worthless and said IDENTICAL anyway**: the park had no
materials, so all nineteen turns were refusals, and two identical piles of "no
such room" prove nothing. Rebuilt with `dig 400` and a retrying build helper --
the same setup `dev/empty_rooms_smoke.py` uses, and for the same reason -- the
comparison then covered spending treasure by name, expand-all across three
rooms, shrink, and the ran-out-of-materials tail. Byte-identical.

**Next, on the same measurement: `looking` (1,186 lines, 19 reaches), and only
then `going`** -- four of going's six reaches are looking things, so lifting it
first would point them all back up. Re-run the count before starting.


### The reach count, taken 2026-08-31

Taken the way `dev/buckets_smoke.py` works -- `LOAD_GLOBAL` off the bytecode,
not guessed from the syntax tree -- by building the call graph among
`tff_play`'s 192 top-level functions (7,390 lines of the 8,922) and asking, for
each candidate bucket, how many `tff_play` FUNCTIONS it would still reach up
for.

| bucket | lines | reaches up | what it reaches for |
|---|---|---|---|
| **building** | 609 | **2** | `_load_amount_words`, `_load_paying_words` |
| **going** | 983 | **6** | `_describe_room`, `_looking_words`, `_nearby_line`, `look`, `_disabled_verbs`, `_lines` |
| **looking** | 1,186 | **19** | catalogs, nudges, `_personality`, `_relation_tier`, ... |

**The order is building, then looking, then going -- and size gets it wrong
twice over.**

- **`building` is nearly free.** Its only two reaches are word-file readers,
  and the rule already settled for those is that a reader wanted by more than
  one bucket goes DOWN to `tff_play_core`. The reaches resolve by an existing
  convention rather than a fresh judgement.
- **`going` must come out AFTER `looking`, not before it.** Four of its six
  reaches (`_describe_room`, `_looking_words`, `_nearby_line`, `look`) are
  looking things. Lift `going` first and those four point back UP into
  `tff_play` -- the exact mistake both earlier splits made. Lift `looking`
  first and `going` is left reaching for two.
- **`looking` is the biggest AND the most tangled**, which is why "do the
  biggest first" keeps being wrong here.

**Two honest limits.** The bucket memberships are a judgement -- a hand-written
list of roots, closed over the call graph -- so grouping a function differently
moves the count. And only FUNCTIONS are counted, not module-level data. It is a
sighting shot: what it supports is the ORDER, not the exact figures. Re-run it
before starting rather than inheriting it.

---

## How to verify it — this is the important half

The keeper's instruction, and it is not a preference:

> *"I wouldn't rely on the smokes either because those pass for janky reasons
> as it is. I just try and load it and try and play it, and don't rely on my
> log either. Just spin up a scratch park, see what happens... I can't check
> your work."*

That last sentence is the whole constraint. They cannot read Python. Every claim
made to them is unverifiable by them, so the claim had better be true.

**The method, which is now the FIRST of CLAUDE.md's gotchas** (it was rule 8
when this was written; the file has been reordered since), and every part of it earned its
place the hard way:

1. **Play a scratch park before and after**, dozens of commands across every
   verb plus deliberate misses, and compare the replies word for word.
2. **Measure the noise floor first — run the OLD code against ITSELF.** The
   turn extraction reported 41 of 72 replies changed. Pure dice: the old code
   differed from itself by exactly the same 41. The instrument was mine and it
   was broken — seeded with `hash(cmd)`, and **Python salts string hashing per
   process**, so "the same seed" was a different seed every run.
3. **Then plant a real bug and confirm the comparison bites.** Dropping the
   park one turn too early did not give a subtle diff; it hung the session.
4. **Cover the NESTED turn.** `yes` to a did-you-mean re-runs the original line
   through the front door — the only thing in normal play that nests, and
   exactly what `begin_turn`/`end_turn` handle. The first session missed it.

The scripts are disposable and were kept in the scratchpad, not in `dev/`.
Re-write them; do not resurrect them.

**But do not conclude the smokes are useless.** `play_smoke` caught what 101
identical replies could not: `tff_play_turn` first did
`from tff_engine import save_state`, taking a private copy at import. The park
saved correctly every time and both sessions were identical, because nothing
was wrong with the OUTPUT — but anything later swapping that function was
invisible, and the module had stepped out of the door everything else watches
through. **Reach the engine through the module.** Playing asks "did it say the
right thing"; a smoke can ask "is it still going through the same door".

---

## Corrections to earlier documents

Three things previously written down turned out to be false. They are corrected
in place, and listed here because a wrong note is worse than no note.

1. **`needs-actions-and-lookup-tables.md` predicted the `care` fork would
   collapse into a lookup.** It cannot. Room meters and creature needs are
   deliberately separate systems (open decision 1 of that same document), so a
   care verb must declare which of the two it touches, and `both` / `meters` /
   `affection` are the three useful combinations. The fork is the rule. What
   was actually wrong beside it was five copies of one ternary.

2. **"Eight threshold ladders collapse into one table" was wrong**, and the keeper
   called it before a line was written: *"I have a weird feeling the shapes may
   or may not be as simple as they looked at first glance."* Reading all eight
   found **three shapes and two non-ladders**:
   - meters, bonds and moods compare `>=`; both need ladders are mostly `>`;
   - **one ladder disagrees with itself** — `needs you teach` was written
     `at < 0.66 else learned`, so 0.66 IS learned (`>=`) while `coming along`
     starts strictly above 0.01. **Strictness is per RUNG.** Found by comparing
     every ladder against its old code at 515 values: 2,575 comparisons, ONE
     mismatch, at exactly 0.66;
   - **mood is not a ladder** — it returns a WORD and its bottom rung is
     conditional (someone sitting with their family is not lonely because you
     went to sleep). Only its floors moved;
   - **life stages are not a value ladder at all** — two clocks (wall-clock
     `mature_at`, aged `cat_age_seconds`), per-species thresholds, 0 meaning
     "never", missing meaning "mature". Still to do, and its own shape.

3. **`tff_play_core`'s "cannot be separated" note**, corrected above.

---

## Open, and the keeper's to answer

- **`are_related` still doesn't read `family.txt`.** Add a cousin and it counts
  for nothing when deciding who is too closely related to breed. The fix wants
  the family table to live in `tff_engine` rather than the text layer — *"who
  is related to whom" is a fact about the world, not about words* — which is a
  real move, not a small one. Pairing rules (item 6 of
  `what-survives-without-a-model.md`) hit the identical wall and would be
  nearly free afterwards.
- **A rung cannot be ADDED**, only moved. A new rung needs a word for it in
  `meters.txt` / `needs_words.txt` / `how_close.txt` / `describing.txt`.
- **Grandparents are possible but not shipped.** Births stamp
  `grandparent_pair_ids`; adding the four lines to `family.txt` is their call,
  not a maintainer's.

## The one thing not to get wrong

They cannot check any of this. The smokes and the played sessions are the only
things standing between a confident sentence and a park that quietly stopped
working. Their guards caught **seven** separate mistakes in this session alone —
the vocab ratchet three times, the top-up smoke, the grammar sheet, `__all__`,
and `play_smoke` — every one invisible by eye, every one otherwise surfacing
weeks later as *"my words vanished"*.

Run them. Read what they print. Then go and play the park anyway.
