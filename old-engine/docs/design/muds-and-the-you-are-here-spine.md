# How MUDs parse, and the two bricks that follow ("you are here")

Design note, 2026-07-24. **Written by Claude, for the next Claude** -- not a
document the keeper authored, and not to be handed back to them as theirs. The
decisions in it are theirs; the prose and the recommendations are Claude's.
Plain-language on purpose. This is
the plan we agreed on — read it, steer it. It sits above
`let-species-live-here.md` (that note is Brick 1 below).

> **2026-07-25 — the parser rebuild has its own note now.** MUD-move #2 below
> ("every word in a hand-editable table") is called "TFF's strength," but the
> front-yard bug proved it's only half-true: room-type words and the verb tables
> are still hard-coded in Python. The keeper chose to fix that properly ("B"), not
> patch it. That work — the scoped resolver + surfacing all vocabulary to files —
> lives in **`every-word-in-a-file.md`**, which carries a resume ledger. Read
> that note's ledger first if you're continuing the parser work.

**Status (2026-07-24):** Brick 0 + Brick 1 shipped (the "let mice live in the
mouse house" verb + editable `living.txt`). Brick 2 (this note's "you are here")
is built and tested: per-player location, `go`/`enter`/`visit`/`leave`/`where am
I`, a bare `look` that shows the room you're standing in, and `let mice live
here`.

**The "care for everyone" arc (decided with the keeper, 2026-07-24).** The insight:
the whole-park bulk actions (`care for all`, `refill all`) were *scaffolding* for
the old flat layout — with no way to *be* anywhere, reaching everywhere at once
was the only way to tend or survey. Now that you can stand somewhere, that
scaffolding comes down. The real need hiding inside it was *seeing* everything,
which belongs to a compact **view**, not a bulk command. Three bricks:

- **Arc-Brick 1 (SHIPPED):** the paginated park survey. `look park` and `list
  rooms` converge on one compact, paginated report (rooms as rows; village /
  den / who-needs-love / expecting / nudge folded into a footer shown once).
  `_paginate` gained a `footer`. This is what the retire-redirect will point to.
- **Arc-Brick 2 (SHIPPED):** the **village and the den are places** — `go to the
  village` / `go to the den` (synonyms: sanctuary / nursery), be in them, a bare
  `look` shows them, `where am I` names them, `leave` steps out. `_here` now
  holds a room id OR 'village' / 'den'; `_here_kind` / `_resolve_place` interpret
  it. Rooms, village, den: all somewhere you can stand.
- **Arc-Brick 3 (SHIPPED):** tending goes **per-place**. A bare `care`/`pet`/
  `refill` (or an untargeted whole-population word — `everyone`, `all`, `refill
  all`) tends the place you're standing in: a room, the village, or the den
  (`_care_den` for the den; the village falls through to existing village care).
  From the park it gently redirects ("step into a room, or 'look park' to see
  them all") — the reach-the-whole-park bulk retired. Aimed care (`pet the
  cats`, `care for everyone in Indoor 2`, `refill the water in Glade 4`) is
  untouched. Gate: `_is_care_here_word`.

**The care arc is complete.**

## Where we are — end of 2026-07-25 session (READ THIS FIRST on resume)

Everything below shipped to `master`, each its own commit, each with
`play_smoke` coverage verified failing-on-old first. Whole suite green
(play, fumble/2500, did-you-mean, console, engine).

**Shipped this session (in order):** the "let mice live here" verb + editable
`living.txt`; the paginated `look park`/`list rooms` survey (footer holds
village/den/nudge; hint names a real room); village + den as places you can
`go to`; per-place `care`/`pet`/`refill` with the whole-park bulk retired to a
redirect; **Brick 4a — public rename of the village/den** (`rename the village
to X`; the near-vestigial `village_name`/`den_name` save fields wired to the
text layer + full display de-hardcode via `_village_name`/`_den_name`/`_cap`;
built-in words never stop resolving); **the den countdown** (`_den_countdown`:
each den row shows "about <time> to give them a room", drops the redundant
breed tag).

**Queued, in the order the keeper wants them:**

1. **Brick 4b — PRIVATE per-player names.** `remember the village as <name>`
   → your name for it, nobody else's. Cleanest design: a per-player pass at the
   `command()` boundary that swaps the public/default village-den name for the
   player's private name on the way OUT (so it always shows for them), plus
   input resolution. Watch the edge cases (a creature/room literally named the
   same; substring over-match; default-vs-custom). May touch the server alias
   layer. **Medium, fiddly — do it with fresh headroom, not squeezed in.**
2. **Location-absolute** (see task): every location-relevant op requires being
   in a place. Big. Honest caveat logged: the perf hope is unlikely to pay off
   because the heartbeat ticks the whole world regardless of command scope —
   measure before claiming.
3. **The village/den → role-rooms refactor.** The keeper's chosen architecture
   ("we're making a proper MUD anyway"): village/den become rooms in
   `state["rooms"]` with a `role` + flags (no decay, no breed, not adopt-
   targetable), a load-state migration for old saves, and every decay/breed/
   adopt/homecoming loop guarded. ~50 read-sites across engine (20) / play (25)
   / server (6). **The biggest, riskiest piece — engine-deep, world-model. Do
   it fresh, in careful steps, leaning hard on `headless_smoke` (no breeding or
   decay in the sanctuary; den homecoming intact).** Note: the public rename
   already shipped WITHOUT this (the fields existed), so the refactor is now
   decoupled from the rename — it's for the MUD/location-absolute direction.

Survey display decision (the keeper's): even once village/den are rooms, they stay
in the survey **footer**, not the main room list — they're special.

## The starting point

Two gaps in TFF today:

1. You can't be **in** a room. Commands act on the whole park at once — there's
   no "you are here."
2. Rooms have criteria (which species a room accepts), but **no way to change
   them by typing.** This is the "the mouse house won't take mice" bug.

And one insight: **one solves the other.** If the game knows which room you're
standing in, then "let mice live *here*" has an obvious meaning, and the whole-
park spam has a natural place to stop.

## How MUDs parse (five moves)

MUDs almost never memorise whole phrases. They read a sentence by its **shape**
and look every word up in editable tables. Five pieces — and TFF already has
three of them:

1. **Verb → thing → little word → thing.** "put sword *in* chest." The joining
   words (*in, into, to, here*) are a small known list. → **Partly missing.**
   The parser strips articles and picks out verb + objects, but there's no tidy
   "two things joined by a little word" grammar. "Let mice live *in* the mouse
   house" needs exactly that.
2. **Every word looked up in a hand-editable table** — verbs, names, even the
   joining words. → **TFF's strength.** `park_words/*.txt` already is this.
   We extend it, never hard-code.
3. **"Which one do you mean?" instead of failing.** → **Already have it**
   (`_Ambiguous`, `_DidYouMean`).
4. **Being *in* a place decides what you can reach and see.** "look" shows your
   room; you can only touch what's here. → **The missing piece.** The "you are
   here" spine. It makes "let mice live *here*" mean something and stops park-
   wide spam at the source.
5. **Noise words thrown away** (please, the, gently). → **Already have it** (the
   politeness stripper, `_normalize_input`).

So the two gaps line up exactly with the two MUD pieces TFF is missing — #1 and
#4. Nothing here fights the design; it extends the text-file pattern already in
use. Keeping the "little words" in a text file is the through-line that keeps the
whole thing language-swappable later (the keeper's multi-language goal).

## The plan, as small bricks (in order)

**Brick 0 — the "little words" file.** An editable list of joining words (*in,
into, to, here, live, lives, belong*…), same shape as `everyone.txt` /
`everywhere.txt`: `_seed_file` a generous default, read fresh each turn, fall
back to code defaults if the file can't be read. Tiny and safe. It's the piece
the guest-list verb (and later, location) lean on instead of hard-coded English.

**Brick 1 — "let mice live in the mouse house."** The guest-list verb from
`let-species-live-here.md`. Generous seed file of trigger words; reuses the
engine's existing `plan_room_retype` / `apply_room_retype` (which widen
`allowed_species` safely and never evict on a widen); near-misses raise
`_DidYouMean` and ask back rather than walling. You still *name* the room here —
location isn't required yet. Bundle the small siblings from that note (plural
`adopt mice`, the reworded refusals). Ships with `dev/play_smoke.py` coverage,
each check verified to fail on the old code first.

**Brick 2 — "you are here" (location).** A sense of which room you're standing
in, per player. `look` shows your room by default; `go` / `enter <room>` moves
your vantage; `here` resolves to that room. Then "let mice live here," `breed`,
and `look` all quietly scope to where you are, and the whole-park spam stops.
This is the big one — it touches many verbs and the multiplayer per-player state,
so it gets its own planning conversation before any code.

**Brick 3 — the rest of room editing** (capacity, maybe room type) from text,
once "here" makes "this room" cheap to refer to. `rename` already exists.

## What we do first

Build **Brick 0 + Brick 1 together** as the first real unit — it's the design
note's feature, standalone and useful today, no location needed. Then plan
**Brick 2 (location)** as its own conversation.

## Rules this plan must keep (the keeper's, non-negotiable)

- Every new player-typed word lives in a `park_words/*.txt` file with a
  `_DEFAULT_*` seed — never hard-coded. Follows the surfaced-word pattern so it's
  hand-editable and future-translatable.
- Every new player-visible string registers in `DEFAULT_ANNOUNCEMENTS` +
  `_ANNOUNCEMENT_DOCS`, loaded via `_say`.
- Every did-you-mean RAISES `_DidYouMean` (never returns a sentence) and is
  answerable with "yes."
- Every new verb ships `dev/*_smoke.py` coverage, verified to fail on the old
  code first. The smokes are the only safety net.
- Exercise the named-player path the console actually uses (always passes
  `--name`), not just the no-name path.
