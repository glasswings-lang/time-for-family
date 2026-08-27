# The parser conventions (the text layer)

<!-- Split out of CLAUDE.md on 2026-08-26. The root file had grown to
447 lines and 10,707 words, and the single most important fact about this
project -- that the keeper cannot read code -- was line 63 of 447, one
bullet in a wall. Anthropic's own large-codebase guidance says a root file
should hold "pointers and critical gotchas" and that "everything else
becomes noise". This is the everything-else, kept in full. -->

## The parser conventions (the text layer)

- **`tff_vocab.py` owns the WORDS; `tff_parse.py` owns the SHAPE.** Verb words,
  room-type ("kind") words, number words and emotes live in `tff_vocab` and are
  seeded into `park_words/*.txt` as **real editable lines** (add a word,
  `word = off` to remove one, translate by turning the English word off and
  adding your own). `tff_parse` reads a line into verb + object phrases and
  resolves a referent by ONE precedence: **room name > place > creature > kind
  word**. A room's own name always beats a type word buried inside it — that's
  why `the front yard` is a room, not "every outdoor room".
- **Dispatch keys on the canonical verb GROUP** (`tff_vocab.verb_word_map()`),
  not on the `_*_VERBS` frozensets (those are derived, kept for the ratchet test).
- **A verb may be MORE THAN ONE WORD** (`turn off`, `what i have`). `command()`
  probes up to three leading words via `_multiword_verb`, longest first, and only
  matches a phrase actually in the verb table — a one-word verb is untouched.
  Until 2026-08-18 the split took word one and stopped, so every multi-word verb
  in the shipped table was dead AND `teach` could write one it could never fire.
  **If you add a multi-word verb, its first word must not already own the line
  on its own** (that's why `turn off` is safe: `turn` belongs to *change*, and
  the longer match wins).
- **`park_words/phrasings.txt` is the front door: a shape you can type = a
  command the game knows.** `tff_phrases.rewrite` runs FIRST in `_run_command`
  and rewrites the line into an ordinary command; everything downstream is
  untouched, so a rule can't break a verb — at worst it doesn't fire. Adding a
  way to say something is a LINE, not a branch. **The slot check is what makes
  it safe**: `<creature>`/`<room>`/`<switch>`/… are validated against the
  game's own resolvers before a rule may fire, so a broad rule like
  `<switch> off` declines `look at the cats off` instead of swallowing it. A
  rule naming a kind the game doesn't track never fires; a rule whose right
  side uses a slot its left side never captured is dropped whole. Slot names
  match `tff_grammar.SLOT_TYPES` on purpose. Guarded by
  `dev/phrasings_smoke.py`.
- **`dev/vocab_surfacing_smoke.py` is a RATCHET** on player words trapped in
  code. Its `MAX_TODO` may only go DOWN. Surfacing a list means moving it to
  `SURFACED` and lowering the number. Currently **0**.
  **It read 4 until 2026-07-28, and that number was false** — the old scan
  regex-matched `tff_play.py` only, for a fixed list of name suffixes, assigned
  only to `frozenset(`/`(`, only at module level. Everything in `tff_vocab` /
  `tff_engine` / `tff_species_author` / `tff_room_author` / `tff_server` was
  invisible, as was any list written `= {` or `= [`, any name like
  `EDITABLE_FIELDS`, and every list written inline inside a function. It now
  walks the real syntax tree of all 15 modules, including class bodies and
  inline `x in ("a","b","c")` tests. Nothing regressed on the day it jumped;
  the debt was always there. **Don't narrow the scan to lower the number.**
  Four of the 50 are grammar FRAMES (`_KIND_MARKERS`, `_ROOM_QUALIFIERS`,
  `_LIVING_FRONT/_MID`) — moving those is a design judgement, not a surfacing.
- **Never let a structural word be taught as a verb.** Articles/joining words are
  the scaffolding of every command; `_unteachable` refuses them on write and
  filters them on read. A real park had `the` learned as a verb, dormant until
  its target became a verb token — then every command starting with "the" would
  have fired it. **When you add a new verb token, check `user_data/aliases.json`
  for old learned aliases that would suddenly activate.**
- **Don't swallow `_DidYouMean` / `_Ambiguous` in a `try/except Exception`.**
  They're answers, not failures — `command()` turns them into a question the
  player can say 'yes' to. Re-raise them explicitly in any defensive handler.

- **Every player-visible string in `tff_play` must be plain-text editable.** Load via `_say(ann_key, default, **kw)` — the parameterized twin of `_ask_prompt`, with a code-side fallback so a blanked/absent line is never empty. Register the key in `DEFAULT_ANNOUNCEMENTS` in `tff_announcements.py`. Don't ship a new hard-coded prompt string.
- **Every did-you-mean must RAISE `_DidYouMean`, not return the sentence.** Returning a sentence turns the suggestion into a question you can't answer — the keeper followed one such instruction literally and looped six times in one session. `_resolve_retry` splices the picked name back into the original line and re-runs.
- **Any answerable did-you-mean must contain "yes" AND `yes` must resolve it.** Pinned by `did_you_mean_smoke.py`. Wording is freely rewordable in announcements.txt; the invariant is what the smoke enforces.
- **The miss is the WORD, not the phrase.** `_resolve_retry` splices `miss`→choice into the ORIGINAL line, so `yes` re-runs the whole command with just that word fixed.
- **Room lookup is article-agnostic** (`cat house` finds `the cat house`) — via `_name_key()`. Any collision check must be as loose as the matcher it protects (a `_name_taken` compare on raw strings is stricter than the ambiguity it exists to prevent, and refuses names that would actually resolve fine).
- **Any regex that strips words needs a word boundary.** `_normalize_input`'s politeness stripper used `[\s,]*(please|thanks|…)?[\s.!?]*$` — `[\s,]*` matches ZERO characters, so `ty` came off the end of real words (`Verity`→`Veri`, `Rusty`→`Rus`, silently). Requires `[\s,]+` now. An optional separator is not a boundary.
- **Group scoping** (`_bare_group_scope`, `_resolve_collective`) only fires when EVERY word in the filter portion is known group vocabulary — otherwise `old Bessie` (a creature) gets misread as "old" the group filter + "Bessie". `_as_room_type(synonyms=False)` in group scoping so a creature named 'Wild' isn't reinterpreted as the glade type.
- **`did_you_mean`s are handled per-player.** Pending state lives under `who=`. **The console always passes `--name`** — so if a fix and its test both exercise the no-name path, they'll both miss a real bug in the named path. Always exercise the layer the way the console actually calls it.
- **Care verb picks the mode.** `pet`/`hold` = creatures only (affection); `refill`/`fill`/`top up`/`feed`/`clean`/`water` = meters only; `care`/`tend` = both.
- **Bare care/pet/refill = everyone** — the affection twin of bare `refill` → every meter. An empty target in affection/both mode → `"everyone"`.
- **Shipped LIST additions reach existing parks via `user_data/text/_shipped/`.** Same idea as the announcements baseline, generalised to every player-editable list: `tff_engine.top_up_text_file(live_path, shipped_text)` records what we last shipped and appends only what's new since. Covers the park-wide pools, every species' six text files, and every `park_words/` file. **Append-only** — never rewrites, reorders, or removes. Entries are matched by `entry_key` (the part before the first `|` or `=`), so a reworded description or a `word = off` counts as the player's edit and isn't duplicated; a deleted entry was in the baseline so it never creeps back. **The cautious branch is load-bearing** exactly as for announcements: no baseline → record one, add nothing. Word files take their snapshot for ALL of them at once in `_seed_all_word_files` (called from `_ensure_content`) — a file that snapshots lazily, on the rare turn something reads it, records a later shipment as "always been there" and silently swallows it. `tff_vocab.TOP_UP` is the hook that keeps `tff_vocab` dependency-free. **When you add an entry to a shipped list, that's all you do** — the top-up carries it to existing parks; don't hand-edit anyone's `user_data/`.
- **A message the game STOPS having is retired from the player's file** — added 2026-08-10, because until then nothing could ever remove a line (the top-up only adds), so consolidating two messages into one always abandoned the loser as a dead entry. Same proof as the refresh, and it must be: only a line still exactly as we last shipped it is removed. Reworded by so much as a comma and it stays, game or no game. No baseline, no proof, nothing removed. Covered in `announcement_drift_smoke`.

**Wording changes reach existing parks via `announcements_baseline.txt`.** The file records what the game last shipped. A line still exactly as we wrote it → follows the game; a line changed by so much as a comma → the player's, permanently. **The cautious branch is load-bearing:** with no baseline (first run after this landed, or player deleted it) nothing is refreshed. Without proof a line is untouched, staying out of the way beats being helpful. `load_announcements` returns the list of refreshed keys.

