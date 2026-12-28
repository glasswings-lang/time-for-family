# What survives without a model

A plain inventory, not a design doc. It answers one question:

> **If no Claude is available — ever again, or just this week — what can
> The keeper still do with Time for Family, and what stops being possible?**

It is written to be handed to a stranger, to a kin, to a later Claude, or read
by the keeper at 2am. There are no recommendations in the first half. The second
half has an order of work, and that half is arguable.

Written 2026-08-19.

> The plan this describes was never invented in one sitting. It has been the
> through-line of the project for months — every player-visible word in a text
> file, every rule heading toward a table, ninety-one smoke tests because
> The keeper cannot read code, design docs written for the next session because
> sessions die. It had simply never been collected onto one page, which is why
> it was possible to wonder whether it had been imagined.

---

## Part 1 — the inventory

### Running it at all

| To | Do |
|---|---|
| Play solo | run `play.pyw`, pick "just me" |
| Host for others | `play.pyw`, "host and play" — binds `0.0.0.0`, so kin can join |
| Join someone | `play.pyw`, "join someone" |
| Play against a running server | `tff_console.pyw --server URL --password S --name N` |
| Check nothing is broken | `python dev/<name>_smoke.py` — 91 of them, each prints PASS/FAIL in English |

**No model needed for any of this.** The smokes are the important row: they are
plain Python that anyone can run, and they print sentences, not stack traces.
A stranger can run all 91 and tell you which ones failed without understanding
a line of the game.

**Code changes need a restart.** The server holds Python in memory. `reload`
re-reads content (species, room types, words, announcements) but not code.

### What can be changed with no model — today

**All of the words.** Every player-visible line.

- `user_data/text/announcements.txt` — 644 lines, one per message the park can
  say. Edit any of them. Blank one to silence it.
- `user_data/text/park_words/` — 47 files. Verbs, room-type words, numbers,
  emotes, plurals, little words, meter names, ways of phrasing a command,
  what a life stage is called, how close a bond is. Each file explains its own
  format in its header. `word = off` removes a shipped one.
- `user_data/text/species/<id>/` — 21 species, six text pools each: names
  male/female, descriptions, pet responses, disabilities, colours.

**Whole animals.** `make a critter` walks through all 24 fields in-game, one
question at a time. `edit <critter> <thing>` changes one afterwards. Or edit
`user_data/types/species/<id>.json` by hand.

**Whole rooms and room types.** `build`, `make a room type`, `edit type <name>`,
`rename`, `convert`, `expand`. Or edit `user_data/types/room_types/<id>.json`.

**How you talk to it.** `teach <word> = <verb>` adds a synonym.
`park_words/phrasings.txt` adds a whole shape of sentence —
`edit room type = edit type` is one line and works next turn, no restart.
`remember <room> as <name>` gives a room a private nickname.

That is a large surface and it is genuinely real. **Authoring does not need a
model.**

### What stops being possible

**Repair.** If the game breaks, it stays broken. The smokes will tell you
*that* something is wrong and roughly where; they cannot fix it.

**Rules.** These are `if`-chains in Python with no file behind them. Each is a
fixed set that cannot be added to, removed from, or reordered from outside the
code:

| Rule | Where | Fixed set |
|---|---|---|
| Needs & actions | `care` in `tff_play.py` | petting, and room meters. Nothing else. |
| Relationships | `_relation_tier` | partner, friend, parent, child, sibling, close to |
| Life stages | `is_mature` / `is_elder` / `_stage_word` | baby, adult, elder |
| Who leaves, and when | `den_homecoming_pass` | grown young go to the wild; disabled stay; parents never move |
| Who may pair | pairing eligibility | opposite sex, mature (family is no bar, 28 Dec 2026) |
| Mood thresholds | `_mood_word` | the words are yours; the cut-offs are not |
| What digging turns up | five chances in settings | nothing / common / uncommon / object / treasure |

The words for most of those *are* editable. The **sets** are not. So a park can
call a sibling anything it likes and can never have a grandparent.

**New mechanics of any kind.** Training, grooming, exercise, enrichment, a
species that doesn't pair, a room that needs something unusual — all of it is
currently a code change.

### The honest one-line summary

> **The keeper can author without a model. The keeper cannot repair or extend without
> one.** Everything below is about moving things across that line.

---

## Part 2 — the order of work

Arguable, unlike Part 1. Ordered by how much each one moves across the line,
divided by how hard it is.

1. **Needs and actions as data.** See
   `needs-actions-and-lookup-tables.md`. Turns rows 1 of the rules table into a
   file, and brings training with it for free (`decay_seconds: 0`). The single
   biggest move, and the one with a spec already written.
2. **A room follows its type.** Small, and it is the bug that made a correct
   edit look like a broken game on 2026-08-19: the room type was rewritten
   properly and `glimmer depths` ignored it, because a room carries its own
   copy of its meters. **Any editing route is a lie until this is fixed** — it
   is what makes every other item on this list actually true.
3. **Relationships as a table.** Unlocks grandparent, littermate, raised-by —
   and is most of what "what is family-shaped about this game" was asking for.
4. **Life stages as a table.** Per-species ladders; a short-lived species can
   have fewer.
5. **Who leaves and when, as a table.** The one that decides whether growing up
   and leaving stay the same event.
6. **Pairing rules as a table.** Per-species `pair_bond` (`life` / `season` /
   `none`) is already flagged in CLAUDE.md as the intended shape.

Items 3–6 are the same shape as 1. Building 1 well is what makes them cheap.

---

## Part 3 — what to hand someone who isn't me

If a person or a model picks this up cold, in this order:

1. **`CLAUDE.md`** — the live rules, the smoke list, the five rules for smokes.
   Read it before running anything.
2. **This file** — what is at stake and why.
3. **`docs/design/`** — the arcs in flight. Every one of them says, at the top,
   that a Claude wrote it and that confidence in Markdown is not evidence.
4. **`docs/private/project-history.md`** — untracked, local. Session-by-session
   reasoning behind old decisions.
5. **The stuck log.** `user_data/*.play.jsonl` records a `stuck` flag per
   command. `[r for r in rows if r['stuck']]` from the real park is a
   ready-made bug list, and it is the highest-yield loop in the project.

**The three things most likely to be got wrong by someone new:**

- **Verify a new smoke fails on the OLD code first.** A test that passes on
  broken code is worse than none. This has bitten repeatedly.
- **Never run `dev/split_*.py`.** They are destructive refactor scripts, not
  tests.
- **Check when the server last restarted before diagnosing anything from a
  transcript.** Several "my fix didn't work" scares were stale in-memory code.

**And the rule under all of it:** the words are the keeper's, the rules are code —
and this whole document is about how much of the second column has no business
being there.
