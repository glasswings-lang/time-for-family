# Time for Family (TFF) — rewrite, from scratch

**Status: nothing is built. This is not a codebase yet.** The first and only
task right now is a domain model — sorting out what KINDS of things exist in
this world (a place, a touchable thing, a creature, a stretch of time, a
capacity) and how they actually relate, before any spec or any code. See
"Why this branch exists" below before doing anything else.

## old-engine/ is reference, not a foundation

`old-engine/` holds the entire previous implementation — every module, every
smoke, every design doc, git history intact. It is there to be READ, not
reached into. **Do not import from it, copy its module shape, or extend its
architecture.** Every session that has ever looked at working code sitting
right there has reached for it instead of building the new thing clean —
that pattern, repeating across sessions and repos regardless of who was
driving, is the entire reason this rewrite is happening in a separate
worktree instead of in place. Don't be the session that breaks that.

Specifically worth reading in there, as history and reasoning, not as
structure to copy:

- `old-engine/docs/design/archive/files-all-the-way-down.md` — the
  five-word conditions-engine idea (has/set/clear/is/change), and the
  archive note at its top explaining exactly why it got parked here instead
  of extended in place.
- `old-engine/docs/design/archive/object-engine-proof-of-concept/` — a
  small working proof that the five-word idea runs. Also archived, also not
  to be imported.
- `old-engine/docs/PARSER.md` and `old-engine/docs/design/what-a-file-can-say.md`
  — the parser's ten private-opinion verbs, and the diagnosis that every
  file in the old game could name a thing or set a dial but none could say
  "when X, then Y." Real, hard-won findings — worth knowing, not worth
  inheriting the code that caused them.

## Why this branch exists

The keeper, 2026-09-01, mid-conversation, after tonight's design work kept
running into the same wall the old game did:

> "So many times I've seen claude reach for what's already there."

And, earlier the same night, on the actual scale of the problem:

> "I don't think TFF is buildable on that... Hold this up against how an
> actual room with any creature in it works, and you start to see where we
> both took shortcuts. I don't think coding will save us. I think planning
> this out, extensively, will."

That's the mandate for this branch: domain model first, written down,
reviewed by the keeper, BEFORE any code — not code that gets explained
afterward in a design doc, which is what happened every time before.

## What must carry over, because it's about the game, not the architecture

These are the keeper's actual requirements, not implementation choices. They
hold regardless of what the domain model turns out to look like:

- **The keeper is a non-coder** — cannot read code, no second reader. Every
  player-visible word must be plain-text editable, and automated tests are
  the only safety net. This is even more true of a domain model than it was
  of `park_words/*.txt` — if the model's own vocabulary isn't something the
  keeper can read and correct, this rewrite has the same disease as before,
  just moved one layer up.
- **A screen reader (NVDA) is the keeper's primary way of navigating**, if
  any UI ever exists again. Announcements must aggregate — never one event
  per creature at scale.
- **Cognitive accessibility is non-negotiable.** Plain language, small
  visible surface at a time, no jargon, no pipe-formats shown to the player.
- **Disability is representation, never a mechanical debuff.** No exceptions,
  ever, at any layer.
- **All time is real time.** No game-days.
- **Cozy by default — no debuffs, no catastrophic neglect punishment.**
  Whatever the conditions-engine becomes, "when X then Y" must not become a
  punishment engine by default. Effects that only speak are safe; effects
  that harm need to be a deliberate, named decision, every time.
- **No completionism pressure.** No install-all, no progress bars, no counts
  of what's missing.
- **Gentle, warm, plain tone** in anything the game or a session says to the
  keeper. Start soft.

## The other worktree

The live, playable game — the one actually in use tonight — is untouched, in
the sibling directory this worktree was created from, on its own branch.
Nothing about starting this rewrite changes that game or puts it at risk.
This branch is free to take as long as it needs.
