# Time for Family (TFF)

> **New work does not go here.** As of 2026-09-07 this folder is the OLD game.
> It still runs and it is still the keeper's park, so it is kept working — but
> the rewrite is `C:/git-src/tff-rewrite`, it is its own repository, and its
> `CLAUDE.md` is the one to read. A week of work landed in here by mistake
> because nobody remembered that folder existed. Before editing anything under
> this folder, check that the old game is really what was asked for.

Python cozy creature-park sim. Players adopt and care for animals across rooms,
watch them mature, pair, breed, age into elders, produce items. Played by typing
plain sentences.

**One front door:** `tff_play.command(save_path, text)` — driven from
`tff_console.pyw` or over the multiplayer server. There is no GUI; it was
retired 2026-07-14 and its modules deleted in `a341aa3`. Everything is
text-first because text is all there is.

---

## Read this first. It outranks everything below it.

TFF has one primary keeper, and the rules below come directly from what they
have asked for and from sessions where ignoring it caused real harm. They are
requirements, not preferences. (Written generically on purpose: a repository
is a public place, and a person's access needs are theirs to disclose, not a
maintenance note's. The requirement is what a future session needs; whose it
is, is not.)

- **The keeper is a non-coder** — cannot read the code or the tests, and has no second reader to fall back on. Every player-visible word must be plain-text editable (`park_words/` files + `announcements.txt`), and **the smoke tests are the only safety net**. Any new feature MUST ship with smoke coverage.
- **A screen reader (NVDA) is the keeper's primary way of navigating.** Every UI must work via keyboard + screen reader. Numeric inputs use `wx.SpinCtrl` / `wx.SpinCtrlDouble` / `wx.TextCtrl`, not `wx.Slider` (Slider doesn't announce value changes on Windows under NVDA reliably; rapid arrow-key holds flood the announce queue). Buttons use `&Letter` mnemonics.
- **Cogacc (cognitive accessibility) is non-negotiable.** Plain language, ≤5 things per visible screen, every input field labeled, no jargon, **no pipe-formats in user-facing UI**. Symmetric add/remove. Help text in low-contrast gray below or above input groups.
- **Disability is a respectful representation feature, not a debuff.** This is design-load-bearing (see the comment at `maybe_disability()`). A creature with a disability can pair, breed, raise babies, take affection, age, and be adopted exactly like any other creature. **No mechanical penalty applies, ever.** The only place `cat["disability"]` is consulted is auto-emigration: disabled creatures stay in the village rather than auto-leaving for the wild. Modders write descriptions in `disabilities.txt`; shipped species default to `disability_chance: 0` and an empty pool. **Don't link disability to inbreeding-as-debuff framing** — the inbreeding multiplier raises the *roll rate* but doesn't change what disability *means*.
- **No more notebook tabs in the room navigator.** The room picker is now a `wx.ComboBox` (read-only, type-ahead) above a `wx.Simplebook`. Page changes flow through `MainFrame._select_book_page` which uses `book.ChangeSelection` (not `SetSelection`) so it doesn't yank focus. The combo-handler re-focuses the picker via `wx.CallAfter` after each swap so arrow-keying through rooms doesn't kick the user out. **Don't reintroduce a Notebook here** — tab-strip navigation through 12+ rooms was the cog-acc problem this redesign solved. (Small fixed tabs elsewhere — like the Settings dialog — are fine.)
- **All time is real time, no game-days.** Every age field on creatures and species is in real seconds (`age_seconds`, `elder_age_seconds`, etc.). Old saves and pre-redesign species JSONs auto-migrate via the backward-compat readers (`cat_age_seconds`, `species_elder_age_seconds`, `species_old_age_seconds`, `species_starter_age_range_seconds`). The legacy `seconds_per_game_day` setting is kept for migration only — don't expose it in Settings.
- **Aggregated NVDA announcements.** Any system that fires events about multiple creatures at once (life-stage transitions, wild emigration, sanctuary arrivals, settled, basket-ready) MUST aggregate into a single line when more than one fires in the same check. The pattern: pass a list to a `_announce_*` helper that picks `_one` vs `_many` template variants. Per-creature announcements at scale flood NVDA's UIA queue and freeze the screen-reader, just like the AppendText-per-chunk problem.
- **Don't AppendText per streaming chunk** — same NVDA flooding cascade as Hearthkin. TFF doesn't currently stream LLM output, but if it ever does, buffer and paint atomically.
- **Don't push the player toward content completionism.** No "install all" buttons, no completion counters ("X of Y species installed"), no progress bars on optional content. Show one option at a time, make pickers easy to dismiss without feeling incomplete, and don't surface counts of un-installed content. The keeper has described a strong completionist pull — optional rosters start to read as obligations. Treat that as a design constraint, not a quirk.
- **Mixed-species rooms are bad UX for this keeper.** Don't design features that encourage one room to hold multiple species. Prefer narrow `compatible_room_types` per species; lean toward species-specific room subtypes ("rabbit hutch") rather than broad shared rooms. This is why the make-a-room flow exists — a species should be able to have its own home.
- **Sensitive tone.** Keep responses gentle, warm, and plain — short kind sentences, not briefing-voice. Dense/abrasive delivery lands badly. Start soft.


**Why this is at the top now.** Until 2026-08-26 it was line 63 of 447, one
bullet in a 10,707-word wall — and it kept losing to whatever else was on the
page. It is not a preference among preferences. It is the fact that decides
whether any other choice here is right.

**The practical consequence, stated once:** there is no second reader. Every
established practice for working safely at this scale assumes a human reviews
the diff. That step does not exist here. Whatever substitutes for it — a plain
-English recorded session, a smoke, a document the keeper can actually read —
is load-bearing in a way it would not be on another project.

---

## Design values to preserve

- **Cozy by default — no debuffs.** Creatures live full lives, every animal you adopt thrives, and the game doesn't punish neglect catastrophically. Avoid mechanics that introduce "things go wrong if you don't engage perfectly."
- **Modder-friendly storage.** All species, room types, and text pools are plain JSON / line-per-entry text files. Modders are first-class users — every UI editor writes back to those files, and players can hand-edit if they prefer.
- **A word file must work BOTH ways.** Taking your word IN is half a job; the park has to say it BACK. Several files ran one way for a long time and it is the worst failure shape in this project: you make the change, nothing happens, and the reasonable conclusion is that the whole system is broken. When you add a word file, ask what the park PRINTS for that thing, and make that come from the same file. `how_close.txt` and `describing.txt` are the pattern — a fixed set of tiers on the left (a rule), your word on the right. Guarded by `dev/two_way_words_smoke.py`.
- **Never hard-code a whole SENTENCE either.** The vocabulary guard only looks for bags of words; a prose sentence slips past it and past the announcement registry both. Register a key and say it through `_say`. Guarded by `dev/hardcoded_sentences_smoke.py`, which is a ratchet at 69 and may only go down.
- **Words are the keeper's; rules are code.** Any word/name/mapping a player might change goes in an editable text file BY DEFAULT — never hard-coded. `park_words/*.txt` is the pattern. Hard-coding vocabulary moves creative direction — the part the keeper CAN do — out of reach. See `feedback_vocabulary_belongs_in_text_files` in user memory.

---

## Where to look for what

**This file is pointers and gotchas only.** The detail lives in `docs/`, and a
wrong note in one of those is worse than no note — check the file is on disk
and says what the doc claims before believing it.

For the keeper, in plain language, no code:

- **`docs/WHAT-THE-GAME-IS.md`** — what the game is, what the pieces are, how
  they interact, and what state the park is actually in. Start here.
- **`docs/WHAT-EACH-FILE-DOES.md`** — every module in one plain line, plus an
  honest account of what is still mixed into the wrong place.

For a session working on the code:

- **`docs/LAYOUT.md`** — what is in which module, in detail. The shelf pattern,
  the bucket stack, what may import what.
- **`docs/TESTING.md`** — the smokes, every ratchet number, and the eight rules
  for them. **Read it before changing or removing a smoke.**
- **`docs/PARSER.md`** — how a typed line becomes an action. Verb tables,
  multi-word verbs, phrasings, did-you-means, group scoping.
- **`docs/CONVENTIONS.md`** — how to add a setting, a species, a verb, a word
  file, a player-visible string. Read before adding any of those.
- **`docs/WORLD-AND-SERVER.md`** — the world model (den, village, pairs,
  adoption), the multiplayer server, the hearthkin bridge, and the
  stale-server trap.
- **`docs/design/`** — Claude-written notes for the next Claude. **Never present
  one back to the keeper as their own work.** Confidence in Markdown is not
  evidence; several have been wrong.
- **`docs/private/project-history.md`** — untracked local archive of
  session-by-session work logs.

### The design notes worth knowing exist

- **`sorting-the-marbles.md`** — read before touching `tff_play.py`. The bucket
  refactor, why the ordering is by dependency and not by size, and how to
  verify a refactor by playing the park.
- **`reading-an-old-play-log.md`** — read before replaying the stuck log. A
  stuck line can be a bug, a thing fixed weeks ago, another player's turn, or a
  word the keeper can simply teach — **and replaying against a park from a
  different week produces a bug list that is pure fiction.**
- **`what-survives-without-a-model.md`** — what the keeper can still do with no
  model available. The reason most of the queue is the shape it is.
- **`what-each-smoke-guards.md`** — the long account behind every smoke.
- **`rooms-that-are-places.md`** — why a room is a concept, not a space.
- **`what-kind-of-thing-is-it.md`** — the map of what the park is MADE of,
  sorted by what kind of thing each piece is. Read it before designing any
  condition language or object engine. Its headline finding: the park has
  **six measures** (room meters, needs that run out, needs you teach,
  affection, bonds, age) and treats them as six features, when they are one
  shape — value, direction, speed, named rungs. Unify those first or every
  `when` grows its own special case. Also: nothing holds state on an
  individual item, which is the exact gap under the laser pointer.
- **`what-a-file-can-say.md`** — **read this before adding another word file.**
  Every file in the park can NAME a thing or set a dial on it; none can say
  "when X, then Y". That is why mechanics need a coder, and it is hiding inside
  "words are yours, rules are code" — a rule that is right about naming and has
  been silently doing a second job.
- **`placing-things.md`** — relations, not directions. How a room gets a real
  description: things placed on/under/beside each other, fuzzy words stored but
  never interpreted, and why that needs no geometry at all.
- **`silent-announcements-audit.md`** — **finished 2026-09-02; read it before
  touching any orphaned announcement.** Three real bugs found by checking
  every message `orphan_messages_smoke.py` flags individually instead of
  category-guessing (`ALLOWED_ORPHANS` is 40): things fully computed and then
  silently thrown away — wild emigration never fired at all; elder production
  and an expecting-room warning were computed and discarded. The last 13 were
  then checked by TYPING at a live park, and all 13 are leftovers with a
  living equivalent. **Its most useful page is the method, not the table:** a
  missing producer is not the same as a missing feature, and a park started on
  a scratch save file is NOT a sandbox — `user_data/types/` and
  `user_data/text/` are shared with the keeper's real park.
- **`animals-that-came-from-somewhere-else.md`** — lifesim grows creatures and
  `lifesim/to_tff.py` carries them in. **`breistinn` and `labrithou` are in this
  repo untracked and are why `one_reader_smoke` and `recorded_session_smoke`
  fail** unless their four files are moved aside. The writing that arrives is
  good; the NEEDS are dropped silently (prose where a structure was wanted), so
  the animal lands with nothing to tend — which is the whole of "they're
  boring". The fix is Sage's: the generator should answer the game's own
  twenty-two walkthrough questions rather than writing files round the back.
- **`one-idea-of-a-thing.md`** — **read before adding ANY new kind of thing to
  the engine.** The standard, in Sage's words: *"the engin needs not to insist
  what's possible"*. TFF has a fixed list of nouns (animal / room / object) and
  decides which it has by looking for a `species` key — a guess, not a category
  system. Hearthkeep already answers most of it (two fields; everything else is
  numbers and values; unknown blocks carried without error) and stops exactly
  where relations begin. The primitive is **one reading** — a measure, a state
  and a relation are the same shape. Rules follow **one hop, never a path**, and
  the world SPREADS rather than being queried, which is what keeps it
  debuggable. **Do not bolt `where:` onto moments and do not build sleep as its
  own noun** — both harden the categories this dissolves.
- **`what-a-moment-can-do.md`** — the `do:` half of a moment, QUEUED not built.
  Read before touching moments. Carries the loop answer (**refraction +
  double buffering**, not an iteration cap — one pass, everyone reads the same
  snapshot, changes land at the end), Sage's point that the loop example was a
  MODELLING mistake (one number doing two jobs), and two real gaps found the
  same day: **the park has no time of day** (ambient.txt says "A quiet
  afternoon." at 3am) and **nothing sleeps**.
- **`being-an-animal-in-there.md`** — **Sage's idea, not a plan, nothing built.**
  Being one of the animals rather than only looking after them: you get needs,
  clothes, pockets, warm and cold, so the critters and other players can be a
  ther to YOU the way you are to them. Written down 2026-09-07 so it stops
  living in one conversation. Read it before designing anything player-shaped;
  do not build from it without asking Sage first.
- **`the-next-big-pieces.md`** — what is queued, with the reasoning.
- **`parks-anyone-can-host.md`** — the hosting horizon and the security first.

---

## The module stack, in one glance

Full detail in `docs/LAYOUT.md`. **This block is generated from
`dev/buckets_smoke.py`'s `STACK` and checked against it by
`dev/docs_current_smoke.py`** -- if you add a bucket, the guard will tell
you this list is wrong rather than letting it quietly rot. The shape,
highest first:

```
tff_engine          the world: creatures, rooms, time, breeding, save/load
tff_announcements   every line the game can say

tff_play            the dispatcher, and answering a did-you-mean
  tff_play_news       what happened while you were away
  tff_play_teaching   the park learning your words
  tff_play_switches   turning parts of the park on and off
  tff_play_verbs      the verbs that never grew a family
  tff_play_sound      which cue goes with a reply
  tff_play_frontdoor  what was typed -> something the parser can read
  tff_play_going      moving yourself, moving them, and the shape of the park
  tff_play_looking    what the park shows you when you ask what is there
  tff_play_build      building rooms, growing them, paying for it
  tff_play_settings   the numbers the park runs on, and editing them
  tff_play_catalogs   the lists of what KINDS of thing exist
  tff_play_name       names
  tff_play_breed      new arrivals
  tff_play_care       looking after them
  tff_play_describe   one sentence about one creature
  tff_play_who        working out who -- or what -- you meant
  tff_play_where      where you're standing, and what you were mid-way through
  tff_play_turn       the park for the length of one turn
  tff_play_core       saying things, the word files, name matching
  tff_rules           one reader for every rule file (pure; imports none of ours)
```

**The stack rule, and it is the one that keeps the sorting sorted: a lower
module never reaches up into a higher one.** Python will not tell you when this
breaks — `dev/buckets_smoke.py` will. Add a new module to its `STACK` the day
you make it.

**Never rebind a shared shelf with `=`; mutate it** (`.clear()` / `.update()` /
`[:]=`). A rebound shelf silently forks and the halves drift with no error.

**Reach the engine through the MODULE** (`tff_engine.save_state(...)`), never
`from tff_engine import save_state` — a bound import takes a private copy and
steps out of the door everything else watches through.

---

## The gotchas that would bite you today

1. **Play the park, don't just run the smokes.** For a refactor: play a scratch
   park before and after and compare the replies word for word. Measure the
   noise floor first by running the OLD code against ITSELF. Then plant a real
   bug and confirm the comparison bites. `dev/recorded_session_smoke.py` does
   all of this for you now — 87 turns, whole replies, no fragments.

2. **A pass is a light, not a result.** If you cannot say what a green check
   *proves*, you have not checked anything. A reply with no refusal in it is
   not the same as a correct reply.

3. **Read whole replies, never fragments.** The answer is often below the fold,
   after the while-you-were-away news. Five wrong conclusions were drawn this
   way in a single session on 2026-08-26; one of them deleted a working rule.

4. **If a ratchet improves right after a split, assume the scan went blind.**
   Three did on 2026-08-26 and all three were fake. Source-reading smokes now
   glob rather than holding a hand-written file list — keep it that way.

5. **Every smoke calls `_sandbox.install()` BEFORE importing the game.** The
   rule is about importing at all, not about `dev/` — a one-line `python -c`
   to check a hypothesis will seed and rewrite the keeper's real files.
   Reading her files is safe; importing is not.

6. **An absence check never travels alone.** `check("baby" not in line)` is
   equally true of an empty reply, a crash, or a feature that does not exist.
   Pair it with a positive assertion **from the same reply, in the same
   expression**. Held at 0 by `dev/lonely_absence_smoke.py`.

7. **Verify a new smoke FAILS on the old code before trusting it green.**

8. **A word file must work BOTH ways.** Taking your word in is half a job; the
   park has to say it back.

9. **Never hard-code a player-visible word or sentence.** Register a key and say
   it through `_say`.

10. **The machinery may only shrink.** `dev/engine_size_smoke.py` holds the
    shipped modules at **14814 statements** and it is a hard gate, not advice.
    Every step of moving rules into files must be paid for by deleting what it
    replaces, in the same change. **Do not raise the number to make a change
    fit** -- if it cannot be paid for, that is a conversation with the keeper.
    Comments and docstrings are free; it counts statements, not lines.

11. **Check the server-restart time before diagnosing a bug from a transcript.**
    Multiple "my fix didn't work" scares have been stale in-memory code.

---

## What not to do

- Don't reintroduce a `wx.Notebook` for the room navigator.
- Don't AppendText per streaming chunk (NVDA cascade).
- Don't rebind a shared shelf with `=`; mutate it.
- Don't add mixed-species pressure to rooms.
- Don't add completion counters or "install all" affordances.
- Don't link disability to any mechanical debuff.
- Don't hard-code player-visible vocabulary in Python.
- Don't return a "did you mean" as a sentence — raise `_DidYouMean`.
- Don't ship a smoke without verifying it fails on the old code first.
- Don't run `dev/split_*.py` — those are destructive refactor scripts.
- Don't diagnose a bug from a transcript without checking the server-restart time first.
- Don't raise `MAX_MACHINERY` to make a change fit. Pay for it or ask.
