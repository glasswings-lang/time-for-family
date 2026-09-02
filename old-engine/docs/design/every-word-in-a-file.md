# Every word in a file — the scoped parser rebuild (B)

Design note, started 2026-07-25. **Written by Claude, for the next Claude** -- not a
document the keeper authored, and not to be handed back to them as theirs. The
decisions in it are theirs; the prose and the recommendations are Claude's.
Plain-language on purpose.

This is the "do it right" version chosen over patching. It sits under
`muds-and-the-you-are-here-spine.md` ("we're making a proper MUD anyway") but is
its own large piece: the **resolver + vocabulary rebuild**.

> **If you are a later session picking this up: read "The resume ledger" at the
> bottom FIRST.** It says exactly what is done, what is next, and where to start.
> Do not re-derive the plan. Do not start over. Continue at the first unchecked
> box, land it with a smoke that you verified fails on the old code, tick the
> box, commit. This doc has died to context exhaustion before — the ledger is the
> antidote. Keep it current as you go; it is the deliverable that survives.

## Why (the front yard, and the real disease)

The keeper could not get into **the front yard** — a room's real, public name.
`go to the front yard` looped forever asking "which room did you mean?", and it
had been reduced to using commands that shouldn't exist to reach the animals it
couldn't visit.

The mechanism (a symptom, not the disease):
1. `go_to_room` strips the leading "the", so the resolver looks for `front yard`.
2. No room is named exactly `front yard` (it's `the front yard`), so the
   exact-name check misses.
3. The fallback notices "**yard**" is a built-in synonym for the *outdoor room
   type* and decides the player meant "every outdoor room" → lists all six.

**The disease:** a *word decision* ("yard means outdoor") is hard-coded in Python
(`_ROOM_TYPE_SYNONYMS` in `tff_species_author.py`) and applied by a greedy rule
that fires when a type-word appears *anywhere* in a phrase. `room_types.txt`
shows those built-in words only as **read-only reference comments** — a modder
can add words but cannot see, edit, or remove the ones actively colliding with
their room names. And you can **make a room type**, but making one teaches the
parser no words for it. Built-in types get a secret Python vocabulary; your types
get only their exact name. That asymmetry is the smell.

This breaks the same rooms across the whole class the moment ≥2 rooms of a type
exist. In the keeper's live park today: **the front yard** ("yard"→outdoor), **the
mouse house** / **the bird house** ("house"→indoor), **the glimmer pond**
("pond"→aquatic).

The spine doc calls MUD-move #2 ("every word looked up in a hand-editable
table") "TFF's strength." It is half-true. This rebuild makes it true.

## The principle (the keeper's, non-negotiable)

- **Words are the keeper's; rules are code.** A *word* (which sounds mean which thing)
  belongs in an editable file, seeded from code once, file-is-truth after. A
  *rule* (a real room name beats a bare type word; a type word only counts when
  it is the whole phrase) stays in code — because that's a rule, not a word.
- **Every room type owns its words**, and making a type registers its words the
  same way shipped types have them. No secret Python vocabulary.
- **Word-types are data too.** Not just "welcome = adopt" but the *class* of a
  word (is this a verb? a kind-of-room? a joining word? a life-stage adjective?)
  is looked up, not inferred by which loader happened to match.

## Target architecture — two new modules

Both sit in the text/multiplayer layer beside `tff_play.py`, not the seven-module
GUI core. Import direction: `tff_play` → `tff_parse` → `tff_vocab` → `tff_engine`
/ `tff_announcements`. (Keep it acyclic; `tff_vocab` never imports `tff_play`.)

### `tff_vocab.py` — one uniform word layer

Today there are **23 bespoke `_load_*` loaders** in `tff_play.py`, each with its
own caching, seeding, and parsing, plus a pile of hard-coded `frozenset`/dict
word tables that never reach a file at all. There is no cheap, uniform way to add
"a new kind of word backed by a file" — which is *why* new word-classes keep
getting hard-coded. `tff_vocab.py` is that uniform way:

- One file format for every class: `word = target` lines, `#` comments, blank
  lines ignored — the shape `room_types.txt` / `views.txt` / `groups.txt`
  already use. `target` is the canonical form the word resolves to (verb
  `welcome`→`adopt`; type `yard`→`outdoor`; determiner `every`→`all`; stage
  `pups`→`baby`). A class with no targets (e.g. noise words) is just `word` per
  line.
- One API: `words_of(cls)`, `canonical(cls, token)`, `classify(token) -> {(cls,
  target)}` (a word may belong to several classes — "wild" is a glade-type word
  *and* a possible creature name; the parser disambiguates by scope).
- File-is-truth: a missing file is seeded from the code default, then never read
  from code again. Migrating a hard-coded table = write its seed file from the
  current Python constant and point the loader at the file.
- Fresh-read (or mtime-cached like the existing `*_CACHE` dicts) so a hand-edit
  works next turn, honoring `reload`.

**Word classes** (each a file under `park_words/`; ✔ = already file-backed,
✗ = currently hard-coded and to be surfaced):

| class | meaning | today |
|---|---|---|
| verb | canonical action + synonyms/inflections | ✗ synonyms in `actions.txt` ✔ but canonical tokens + inflections are `_*_VERBS` frozensets ✗ |
| kind (room type) | `yard`→outdoor, `pond`→aquatic | ✗ `_ROOM_TYPE_SYNONYMS`, comments only in `room_types.txt` |
| place | village/den/park synonyms | ✔ `views.txt` / `places.txt` |
| group-determiner | all/every/each | ✔ `grouping.txt` |
| everyone | everyone/critters/all | ✔ `everyone.txt` |
| everywhere | everywhere/all rooms | ✔ `everywhere.txt` |
| life-stage | baby/adult/elder + plurals/synonyms | ✔ `describing.txt` (stage) |
| sex | male/female + synonyms | ✔ `describing.txt` (sex) |
| mood | lonely/happy… | ✔ `describing.txt` (mood) |
| bond | beloved/new… | ✔ `describing.txt` (bond) |
| connective | joining/little words: to/into/in/from/over/here | ✗ inline tuples in `_strip_lead` calls; partial in `living.txt` |
| article | the/a/an | ✗ inline everywhere |
| number | one..twenty | ✗ `_WORD_NUMBERS` |
| ordinal | first/second/that one | ✗ `_ORDINAL_PICK` |
| affirm | yes/yep… | ✔ `answers.txt` (partial; `_AFFIRM` also hard-coded) |
| deny | no/nope… | ✔ `answers.txt` (partial; `_DENY_BUILTIN` also hard-coded) |
| noise/padding | please/gently/i-meant | ✗ `_DEFAULT_ANSWER_PADDING`, politeness partly ✔ `politeness.txt` |
| creature-nick | per-species nicknames | ✔ `creatures/<species>.txt` |
| meter | food/water… | ✔ `meters.txt` |
| paging | more/next/back | ✔ `paging.txt` |
| create | make/new/kind-of | ✔ `create.txt` |
| spelling-fix | fro→for | ✔ `spellings.txt` |
| session/walkthrough | done/cancel/skip/back | ✔ `session_words.txt` (partial; several `_DEFAULT_SPECIES_*` frozensets still hard-coded) |

### `tff_parse.py` — the scoped resolver (replaces the heuristic cascade)

Today resolution is a per-verb pile of overlapping heuristics: `_resolve_room`
(5-step cascade), `_resolve_creature`, `_resolve_place`, `_resolve_room_type`,
`_parse_collective_scope`, `_resolve_group_location`, `_reconstruct_disambig`,
plus `_resolve_retry` / `_resolve_disambig`. Precedence bugs (name vs. type) live
in the gaps between them. `tff_parse.py` is one model:

1. **tokenize** — split; drop noise words (via vocab noise class).
2. **classify** — tag each token by `vocab.classify` *and* a scope pass: does it
   match a live room name / creature name / room type / species in this world?
3. **assemble** — a Command = verb + object-phrase(s) joined by connectives.
   Each object-phrase = optional determiner/quantifier + optional adjectives
   (sex/stage/mood/bond/species) + head noun.
4. **resolve(object-phrase, scope)** → a referent, with **one explicit
   precedence** (this is the rule that kills the bug by construction):
   1. a **named entity** in scope whose name matches the phrase, article-agnostic
      and whole-name (`the front yard` ⇢ the room). **Names win.**
   2. a **bare kind** — the *whole* phrase (article/"room" stripped) is a type
      word → the type (→ "which one?" only when a single room is required and
      several of that type exist).
   3. a **group** — determiner + category, or an everyone/stage/species phrase.
   4. else **did-you-mean** over near names (raises `_DidYouMean`, answerable).

`the front yard` resolves at precedence 1. `yard` alone falls to precedence 2.
No patch — the ordering *is* the fix.

## The phased plan

Every phase is independently landable, ships/keeps smoke coverage, and **leaves
the game fully working** — so a context cut-off never leaves a broken tree. Verify
each new smoke fails on the pre-phase code first.

- **P0 — this doc + resume ledger.** (Done when committed.)
- **P1 — `tff_vocab.py` foundation + room types file-sourced + `_resolve_room`
  precedence fix.** The front yard is fixed as a *consequence*, not a patch.
  Seed a room-type words file from `_ROOM_TYPE_SYNONYMS`; loader reads the file;
  making a room type appends its obvious words. `_resolve_room`: exact match
  becomes article-agnostic whole-name (`_name_key` already exists); the type
  branch only fires when the whole phrase is a type word. Smoke: front-yard +
  mouse-house + glimmer-pond all reachable with several rooms of their type.
- **P2 — verbs into vocab.** Fold the ~18 `_*_VERBS` frozensets + `actions.txt`
  synonyms into the verb class. `_KNOWN_VERB_TOKENS` derives from vocab. Pure
  refactor; whole suite stays green; the verb tables become editable.
- **P3 — modifiers into vocab.** connectives/articles (reconcile with the spine
  doc's "little words" idea + `living.txt`), numbers, ordinals, determiners,
  affirm/deny/padding. Adjective classes (sex/stage/mood/bond) already come from
  `describing.txt` — route them through the vocab API too.
- **P4 — `tff_parse.py` scoped resolver.** Build pure + unit-smoke in isolation
  (`dev/parser_smoke.py`). Then cut callers over one referent-type at a time:
  `_resolve_room` → room-type → creature → group. Each cutover behind its smoke;
  keep the old function until its callers are gone, then delete.
- **P5 — cleanup.** Delete dead heuristics; update `docs/MODDING.md` with the new
  word files and the word-class model; final `dev/vocab_smoke.py`.

## Rules this rebuild must keep (from the spine doc — non-negotiable)

- Every player-typed word lives in a `park_words/*.txt` file with a `_DEFAULT_*`
  seed — never hard-coded. (This rebuild is *about* making that true.)
- Every player-visible string registers in `DEFAULT_ANNOUNCEMENTS` +
  `_ANNOUNCEMENT_DOCS`, loaded via `_say`.
- Every did-you-mean **raises** `_DidYouMean` (never returns a sentence) and is
  answerable with "yes"; the miss is the WORD, spliced into the original line.
- Every change ships `dev/*_smoke.py` coverage, **verified to fail on the old
  code first**. The smokes are the keeper's only safety net.
- Exercise the named-player path the console actually uses (always `--name`), not
  just the no-name path. Pending state is per-player.
- Group scoping fires only when EVERY word in the filter is known group
  vocabulary, so a creature named "Wild"/"Home" isn't read as a type/group.

## Invariants that must stay green every phase

Run the ones that cover what a phase touches; run the whole set before ticking a
phase box: `play_smoke`, `fumble_smoke` (2500), `did_you_mean_smoke`,
`console_smoke`, `headless_smoke`, `question_forms_smoke`,
`typo_forgiveness_smoke`, `announcement_drift_smoke`, `launcher_smoke`,
`species_author_smoke`, `room_author_smoke`.

## The resume ledger — READ FIRST ON RESUME

State: ⬜ not started · 🔨 in progress · ✅ landed (committed, suite green).

| Phase | State | Commit | Resume notes |
|---|---|---|---|
| P0 — design doc + ledger | ✅ | (uncommitted) | This file + spine cross-link + memory pointer. |
| P1 — vocab foundation + room types file-sourced + `_resolve_room` fix | ✅ | (uncommitted, suite green) | `tff_vocab.py` created; front yard fixed. See below. |
| P2a — verb words single-sourced in `tff_vocab` | ✅ | (uncommitted in this doc's view; code committed `bbd1ce5`) | Pure refactor: `_*_VERBS` + `_KNOWN_VERB_TOKENS` derive from `tff_vocab.VERB_GROUPS`. Suite green. |
| P2b — built-in verb words editable in a file | ✅ | (code committed `a8197d9`) | `actions.txt` now supports `word = off` (turn a shipped verb off / rename it); built-ins listed in the seed for reference; recognizer + `known_verbs` + the learn-verb suggester honour the off-list. ADD already worked. OVERRIDE of a built-in word (repoint it to a different action while still typing it) is deferred to P4, when dispatch reads the vocab map directly. |
| P3 — modifiers into vocab | ✅ (partial, by design) | (code committed `bd04100`) | Numbers → editable `numbers.txt` (translate/add/off). Affirm/deny (`answers.txt`), adjectives sex/stage/mood/bond (`describing.txt`), politeness (`politeness.txt`), grouping (`grouping.txt`) were ALREADY file-backed — left as-is (routing them through the vocab API is cosmetic, deferred). Ordinals left in code (0-based index reads badly in a file). Connectives/articles (the ad-hoc `_strip_lead` sites) deliberately NOT flattened — noise-vs-name is positional, so it belongs to the P4 grammar, not a global list. |
| P4a — `tff_parse.py` core, isolated | ✅ | (code committed `31fcc3c`) | Reader (tokenize → verb + object phrases + quantifier) + `resolve_reference` (name > place > creature > kind precedence). Pure, unit-tested (`dev/parser_smoke.py`), NOT wired — nothing in the running game imports it. |
| P4b — cutover to the scoped parser | ✅ | `f74cf85`, `8fec3ff`, `e25e3e9` | Verb dispatch now one group lookup (was ~17 frozenset tests); rename/convert/change read the parser's structured objects (was `rfind` string surgery); room lookup resolves through `tff_parse.resolve_reference` (the precedence rule lives in ONE place). Real-park stuck-log replay: dead ends 4 → 2 (bare place name now walks you there; `out`/`back`/`outside` leave). Whole suite green. |
| P5 — dead ends, verb surfacing, docs | ✅ | `9708fda`, `6f85393`, `6fbb609`, `0ea0ba7` | Both remaining dead ends fixed (emotes → `emotes.txt` + warm reply; `<type> <number>` guides). Verbs seeded into `actions.txt` as REAL editable lines → `vocab_surfacing_smoke` backlog **31 → 11**. `docs/MODDING.md` documents all 23 word files. Plus the structural-word alias fix (see below). |

| P6 — the six remaining word sets | ✅ | `43eaf4a`, `32f3cd0` | Looking words (`looking.txt`: whole-park / this-room / where-am-I), going phrases (`going.txt`), and the creation leads (into `create.txt` as `word = start`). Three places that each carried their own hard-coded copy of the creation leads now share `_creation_lead_alt()`. Backlog **11 → 4**. |

| P7 — the guard was lying; widen it | ✅ | (uncommitted) | `vocab_surfacing_smoke` rebuilt on `ast` over all 15 modules (was: regex over `tff_play.py` only). Catches class bodies and inline `x in (...)` lists. Backlog **4 → 50** — nothing regressed, the scan just stopped being blind. Verified: an injected `_GREETING_WORDS` passes the old guard and fails the new one. |

**P1–P6 delivered what they said.** Real-park stuck-log replay:
**34 work / 26 guide / 0 dead** (was 4 dead at the start of P5, and the front
yard was unreachable before any of this). All 25 smokes green.

**But the arc was NOT complete, and the ledger said it was.** The line below
("the last 4 in the ratchet") was true only of what the old guard could see.
P7 widened the scan and found 50. The lesson worth carrying: *a ratchet is only
as honest as its scanner* — "backlog: 4, ALL PASS" read as proof the job was
done, and it was really proof that four specific regexes matched four things.
When a guard reports a number, check what it looked at before trusting it.

**What is deliberately left, and why (not debt):**

- **The last 4 in the ratchet** — `_ROOM_QUALIFIERS`, `_KIND_MARKERS`,
  `_LIVING_FRONT`, `_LIVING_MID`. Each has exactly one call site and each is a
  grammar FRAME, not a word choice: prefix-strip shapes, "a *kind of*" markers,
  and the scaffolding of "**let** mice **live in** the mouse house". The two
  living ones already merge with the player's `living.txt`
  (`front = set(_LIVING_FRONT) | living`), so they can be extended today, just
  not removed. Moving them is a design judgement about grammar, not a
  surfacing job — don't move them just to lower the number.
- **Creature / group resolution still uses `_resolve_creature`** rather than
  `tff_parse.resolve_reference` (rooms do go through it). Considered and
  declined: that function returns `(creature, location)` and carries a
  forgiving cascade (exact → substring → partial, across rooms/village/den)
  that the shared resolver doesn't model. Routing it through would be churn
  with real regression risk on a working, shipped path, for no player-visible
  gain. Revisit only if a genuine precedence bug shows up in creature lookup.

**What P1 actually landed (2026-07-25):**
- New module `tff_vocab.py`: uniform seed/parse helpers + `KIND_WORDS` (the room-
  type words, moved out of `tff_species_author._ROOM_TYPE_SYNONYMS`, now single-
  sourced) + `kind_words(vocab_dir)` (built-ins merged with the editable file,
  which can add / override / turn OFF a word via `word = off`) + `resolve_kind(…,
  whole_only=)`.
- `park_words/room_types.txt` seed now writes the built-in words as REAL editable
  lines (was comment-only reference). `tff_species_author._ROOM_TYPE_SYNONYMS` is
  now an alias to `tff_vocab.KIND_WORDS`.
- `tff_play`: `_kind_words(include_builtin)` replaces `_load_room_type_words` +
  `_builtin_room_type_synonym` (both deleted). `_resolve_room` step 1 is now
  article-agnostic (`_name_key`) so a real name always wins; step 2b (the kind
  branch) fires only on a WHOLE-phrase type word (`whole_only=True`). `_resolve_
  room_type` loose (build/convert) vs. `synonyms=False` player-taught-only
  (group scoping) preserved.
- Test: `dev/play_smoke.py` front-yard block (isolated save), verified FAILING on
  old code first via a standalone repro. Suite green: play, headless, room_author,
  species_author, fumble, did_you_mean, typo_forgiveness, question_forms,
  announcement_drift.

**Live scratch (update as you work — the exact next action):**

- 2026-07-28 (later): **P8 and P9 landed too.** Catalog verbs
  (`CATALOG_VERB_GROUPS` → `actions.txt`, three inline dispatch copies deleted)
  took the backlog 50 → 46. The two field-name sets + their two printed-label
  twins folded into one source (`CRITTER_FIELD_WORDS` / `ROOM_FIELD_WORDS` →
  `critter_fields.txt` / `room_fields.txt`) took it 46 → 42. Both ship a smoke
  verified failing on the old code. All 29 smokes green.
  **Also fixed, and more important than either:** fifteen of the smokes ran
  against the REAL `user_data/` — running the suite reached into the keeper's live
  park and consumed the one-time creation of the `_shipped/` baseline, leaving
  five word files permanently short of entries the game ships. Repaired by
  blanking those five baselines and letting the top-up re-deliver (verified:
  gaps closed, their own lines kept, no duplicates). All smokes now call
  `dev/_sandbox.install()`; proof is a `user_data` mtime diff across the whole
  suite coming back byte-identical. `console_smoke` also stopped stealing the
  desktop focus mid-run.
- 2026-07-28 (later still): **P10 — yes/no, the last add-only file.**
  `answers.txt`'s loader did `built_ins | your_file`, so `yes = off` silently
  did nothing and it was the one word file nobody could translate. Words moved
  to `tff_vocab.AFFIRM_WORDS` / `DENY_WORDS`; the file now adds, repoints
  (`nope = yes`) and turns off. Backlog 42 → 40.
  **The trap, worth remembering:** `no` is a valid TARGET in this file *and* a
  member of `OFF_TARGETS`. Reading it with the generic off-list turns every
  `x = no` line into a deletion and empties the entire no-list — measured: 15
  no-words → 0. Hence `tff_vocab.ANSWER_OFF_TARGETS = OFF_TARGETS - {"no"}`,
  and `dev/answer_words_smoke.py` pins it. Three call sites in `tff_play` were
  also reading `_AFFIRM` directly, bypassing the file entirely; they go through
  `_affirm_words()` now. **Note:** an existing park's `answers.txt` keeps its
  OLD header — the top-up appends entries, never rewrites comments — so the new
  `off`/translate instructions only appear in a freshly seeded file. Documented
  in MODDING.md rather than rewriting anyone's file.
  **Next action:** the backlog's own list, worst-first. `_ORDINAL_PICK`
  ("the first one" / "that one" — no file at all) and the `_STAGE_PLURALS` /
  `BOND_TIERS` / `_IRREGULAR_PLURALS` group (words the game PRINTS that the
  player can't change) are the next most player-visible.
- 2026-07-28: **P7 landed — the guard now sees the whole codebase.** Backlog
  reads 50, not 4. The registry in `dev/vocab_surfacing_smoke.py` carries a
  one-line reason for every word list in the source.
- 2026-07-26 (superseded by P7): "DONE. No next action." All 25 smokes green,
  real-park stuck replay 34/26/0, the six remaining word sets landed
  (`43eaf4a`), backlog 11 → 4. That was accurate about the *work*, and wrong
  about the *coverage* — see P7.

- 2026-07-25 (later): P2a `bbd1ce5` + flake fix `b2ce6b2` + P2b `a8197d9` + P3
  `bd04100` all landed, whole suite green. **P1–P3 are a coherent, testable unit**
  (front-yard fix + editable room-type / verb / number words). Every player-typed
  word class that made sense to surface now lives in an editable file; what's left
  hard-coded is either already file-backed (answers/describing/politeness/
  grouping) or is positional grammar (connectives) that belongs to P4.
  **Next coding step: P4 — the scoped parser itself** (`tff_parse.py`): replace
  the ~25-branch dispatch + the 5 heuristic resolvers with one tokenize →
  classify (against the vocab layer now in place) → resolve-by-scope pass. This
  is the big, higher-risk structural rewrite — the spine doc's own guidance is to
  do the big one with FRESH HEADROOM, in careful sub-steps, keeping each smoke
  green. It changes no words; it restructures how a line is read. When it lands,
  verb OVERRIDE and fully file-defined verbs/connectives come with it. START a
  fresh session here; the vocab foundation (tff_vocab: KIND_WORDS, VERB_GROUPS,
  NUMBER_WORDS, resolve_kind) is what it resolves against.
- 2026-07-25 (FINISHED): **P5 done — the arc is complete.** Emotes + `<type>
  <number>` dead ends fixed (0 dead in the real-park replay); verbs seeded as
  real editable lines in `actions.txt` (vocab backlog 31 → 11); MODDING.md
  documents all 23 word files. **The night's most important catch:** a real
  park's `aliases.json` had `the` taught as a VERB (learned during the very
  did-you-mean loop that started this work). It was dormant only because its
  target wasn't a verb token; making `out` a leave verb would have activated it,
  so every command starting with "the" would have left the room. Structural
  words are now refused as alias keys on write AND filtered on read, so existing
  poisoned files are neutralised (`0ea0ba7`). Lesson worth keeping: **making a
  new word a verb can activate old learned aliases — check `aliases.json` when
  adding verb tokens.** What's genuinely left is optional: routing CREATURE and
  GROUP resolution through `resolve_reference` (rooms already go through it), and
  the remaining 11 backlog sets (views/queries/phrasing frames).
- 2026-07-25 (earlier): **P4b landed — the parser is WIRED IN and running
  the game.** Dispatch, the two-object verbs, and room lookup all go through
  `tff_parse` now. Verified against the REAL park by replaying its recorded stuck
  commands on fresh copies of the save: 33 work / 25 guide-you / 2 dead
  (was 4 dead). The arc P1–P4 is complete and coherent — safe to hand to players
  after a `tff_server.py --port 8765` restart. What's left (P5) is cleanup +
  optional further routing, not required for play.
- 2026-07-25 (earlier): **P4a landed** — `tff_parse.py` (the scoped parser
  core) built and unit-tested IN ISOLATION, committed `31fcc3c`, NOT wired in
  (the running game is unchanged; `grep tff_parse tff_play.py` is empty). It
  reads a line into (verb, object phrases) and `resolve_reference` picks a
  referent by the name > place > creature > kind precedence. **Next: P4b — the
  cutover** (see the P4b ledger row): wire it into `command()` one referent-type
  at a time, rooms first, old path as fallback, diffing against the existing
  smokes, retiring each heuristic resolver only when dead. This is the careful
  part; each step must leave every smoke green. Everything P1–P4a is committed
  locally, nothing pushed, suite green (incl. new `dev/parser_smoke.py`).
- 2026-07-25: P0 + P1 done, whole suite green. Note for the keeper's live park: the running server
  needs a `tff_server.py … --port 8765` RESTART to load this Python. Their existing
  `user_data/text/park_words/room_types.txt` is the old comment-only seed — the
  fix works regardless (it's the precedence rule), but to SEE the built-ins as
  editable lines that file must be regenerated (delete it → it reseeds in the new
  format on next read). Next coding step: **P2 — verbs into `tff_vocab`.**
