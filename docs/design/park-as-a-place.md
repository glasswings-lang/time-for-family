# The park is a place too (Tier 1 of location-absolute)

Design note, 2026-07-25. **Written by Claude, for the next Claude** -- not a
document the keeper authored, and not to be handed back to them as theirs. The
decisions in it are theirs; the prose and the recommendations are Claude's.
Plain-language on purpose. This
sits **under** `muds-and-the-you-are-here-spine.md` — it's the first, safe half
of that note's queued "location-absolute" item (#2). Read the spine note first.

**Status:** BUILT, 2026-07-25 (both bricks). Bricks A + B landed in
`tff_play.py` + `tff_announcements.py`; `dev/play_smoke.py` extended with
fail-on-old coverage; full smoke suite green. The auto-step-into-new-room nicety
was deliberately NOT built (kept `build` side-effect-free) — one-liner to add it
is `_set_here(save_path, room["id"], who)` before `build()`'s success return.
Tier 2 (aimed/remote care requires presence) remains deferred, not a blocker.

**Why now:** launch-correctness. Today location is *half* enforced — bare
`care`/`pet`/`refill` scope to where you stand, but `dig`, `build`, and aimed
care act the same from anywhere. That inconsistency is the "it'd ship buggy"
smell. This note closes the cheap, safe half of it. The disruptive half (making
aimed/remote care require presence) is **Tier 2 — explicitly deferred, not a
launch blocker** (see the end).

---

## The insight

Two things the keeper named, which turn out to be the same fix:

1. **You should always be *somewhere*.** Right now `_here == None` *behaves* like
   "in the park," but it reads as *nowhere* — you can't `go to the park`,
   `_here_kind` returns `(None, None)` for it, and it's the absence of a place
   rather than a place. Formalising the park as a real location makes "start
   somewhere" true by construction.

2. **You dig *in the park*, not in rooms.** If the park is the outer place you
   stand in, `dig` and `build` are naturally park actions: you gather materials
   out in the park and build a room *into* it. You never dig inside a room.

The copy already promises this — `dig_report`/onboarding strings say *"Start in
the park: 'dig 50'"* and *"dig in the park."* The code just doesn't enforce it.
Tier 1 makes the code match the words already on screen.

---

## The bricks (in order)

### Brick A — the park becomes a first-class place

Behaviour:
- `go to the park` (synonyms: `the grounds`, `outside`) steps you out to the
  park, the same way `go to the village` / `go to the den` already work.
- `where am I` in the park answers *"You're in the park."*
- `leave` from a room / village / den steps you **to the park** (not to a null).
- A bare `look` while in the park shows the park survey (the existing paginated
  `look park`).

Implementation touch-points (all in `tff_play.py`):
- Add a `_PARK_WORDS = frozenset(("park", "grounds", "outside"))`, mirroring
  `_VILLAGE_WORDS` / `_DEN_WORDS`.
- `_resolve_place`: match `_PARK_WORDS` → return `("park", None)`.
- `_here_kind`: return `("park", None)` where it currently returns `(None, None)`
  (both the "no room chosen" and "room was deleted" cases collapse to the park —
  correct: a deleted room drops you back to the park).
- `go_to_room`: accept the park target and store it as `_here = None`
  (park stays the default/home value; we change interpretation, not storage — so
  **every existing save is already "in the park," zero migration**).
- `_here_place_label`: give `"park"` its own branch (it already falls through to
  `"the park"`, so this is cosmetic tidy).
- Bare `look` dispatch: when `_here_kind` is `("park", None)`, route to the
  survey.

### Brick B — `dig` and `build` are park actions

Behaviour:
- Standing in the park, `dig` and `build` work exactly as today.
- Standing in a room / village / den, `dig` or `build` gives a gentle redirect:
  *"Digging happens out in the park — 'go to the park' first, then dig."* /
  *"Rooms are built out in the park — 'go to the park' first."*
- Optional nicety (the keeper's call): after a successful `build`, auto-step the
  player **into** the new room (`_set_here(save_path, new_room_id, who)`), so
  build → you're standing in what you made → `adopt` flows without a `go`.

Implementation touch-points:
- `dig()` and `build()` currently take no `who` and don't read location. Thread
  `who=""` through both signatures and update their dispatch in `command()` to
  pass `who` (this is the one slightly-fiddly bit — a per-player param add).
- At the top of each, `_here_kind(state, who)`; if kind != `"park"`, return the
  redirect `_say(...)`.
- Register both redirect strings in `DEFAULT_ANNOUNCEMENTS` + `_ANNOUNCEMENT_DOCS`
  and serve via `_say` (the keeper's rule: every player-visible string is editable).

---

## Smoke coverage (`dev/play_smoke.py`, each verified failing-on-old first)

- `go to the park` from a room lands you in the park; `where am I` names it.
- `leave` from a room / village / den lands you in the park (not a null state).
- Bare `look` in the park shows the survey.
- `dig` from inside a room redirects; `dig` from the park succeeds.
- `build <type>` from inside a room redirects; from the park succeeds.
- A fresh (never-placed) player is in the park.
- A loaded save with `_here` unset, or pointing at a since-deleted room, reads
  as the park (not nowhere).
- (If the build→step-in nicety ships) after `build`, `where am I` is the new
  room.

---

## Rules this must keep (the keeper's, non-negotiable — from the spine note)

- Every new player-typed word (`park`, `grounds`, `outside`) lives in a
  frozenset/`park_words` seed the same way village/den words do — never a bare
  hard-coded literal buried in a branch.
- Every new player-visible string registers in `DEFAULT_ANNOUNCEMENTS` +
  `_ANNOUNCEMENT_DOCS`, served via `_say`.
- Any "did you mean / go there first" nudge is answerable, not a dead end.
- Every new/changed verb ships smoke coverage, verified to fail on the old code
  first. The smokes are the only safety net.
- Exercise the named-player path the console uses (`--name`), not just no-name.

---

## Deferred to Tier 2 (NOT a launch blocker)

Making **aimed / remote care** require presence — `refill the water in Glade 4`
while not in Glade 4 → "go there first"; `pet the cats` meaning the cats *here*;
retiring `fill water everywhere`. This is the MUD-pure stance but it's more
disruptive and can ship after launch.

**Capture for whoever builds Tier 2:** the `fill water everywhere` /
`_resolve_all_rooms_meter` path looks like it protects a real need (the play log
shows a request retyped five times), but the keeper confirms that was a *meter-naming*
fight — aquatic-vs-other meter words — and those bugs are since fixed. It was
never about reaching many rooms at once. So retiring the whole-park meter reach
in Tier 2 costs nothing; don't preserve it out of caution.
