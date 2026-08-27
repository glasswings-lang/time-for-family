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

## How to verify it — this is the important half

The keeper's instruction, and it is not a preference:

> *"I wouldn't rely on the smokes either because those pass for janky reasons
> as it is. I just try and load it and try and play it, and don't rely on my
> log either. Just spin up a scratch park, see what happens... I can't check
> your work."*

That last sentence is the whole constraint. They cannot read Python. Every claim
made to them is unverifiable by them, so the claim had better be true.

**The method, which is now CLAUDE.md rule 8**, and every part of it earned its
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
