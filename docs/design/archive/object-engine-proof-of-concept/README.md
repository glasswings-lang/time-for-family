# What this is

Working proof that the five-word engine described in `../files-all-the-way-down.md`
runs and passes real turns — read one object file, check a condition, apply
an effect, refuse cleanly when a verb doesn't apply. Written and tested
2026-09-01, never wired into the live game, never committed as real code.

Renamed with `.txt` extensions on purpose so nothing scans or imports these
as live modules. **Not the current plan.** See the archive note at the top
of `../files-all-the-way-down.md` for why this got parked instead of
extended: the condition language here can only check one thing at a time
(no "and"), which is exactly the kind of gap that turns into per-object
special-casing in Python if built around before it's fixed generally — and
underneath that, TFF's own pieces haven't been sorted by what kind of thing
they are yet, which has to happen before any of this is worth resuming.

If a future session picks this back up, read the archive note first, not
just this code.
