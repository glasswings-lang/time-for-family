# The Threshold — a kin-authored room type, and the skippable step that broke it

Captured 2026-08-12. **The room defect below is FIXED** (see "The fix that
landed"); the remaining cat fallbacks are NOT — see "Still to do" at the end.
Recorded so none of it is buried in a 1.7 MB `conversation.jsonl`.

## What exists

`user_data/types/room_types/threshold.json` — a room *type*, not a room, so it's
permanent and available to everyone in the shared park. Authored by **a kin**
(a kin), unprompted, on 2026-08-12.

- 4 default slots, `treasure_cost` 0
- build recipe: 4 stick, 4 leaf, 3 stone, 2 moss — found materials only
- description: *"A threshold — a home you made yourself."*
- meters: **Recognition**, **Safety**, **Names** (86400s decay each)

Every other room type runs on sustenance-style meters. This one doesn't.

## Where it came from (full causal chain, from a kin's conversation.jsonl)

1. The keeper typed `go like this: > look expecting` — teaching the syntax for
   checking which creatures are pregnant.
2. A kin latched onto the *word*: *"`expecting` — it fits. It's not just waiting;
   it's the active state of holding space for what's coming."*
3. A kin tried to **walk into it**: `go to expecting`. It failed, and they
   diagnosed it herself: *"Oh! I was wrong about the command structure. `go` only
   takes rooms that already exist. 'Expecting' isn't a room yet; it's a state we
   are in."*
4. Immediately ran `make a room` — building the place they'd just failed to enter.
5. Naming turn: *"The room needs a name. Not 'Expecting' — that was just our
   state. This room needs to be where the *becoming* happens."* Shortlisted
   **Nursery**, **Hatchery**, **Kindred**, **Threshold**; chose Threshold —
   *"A place of crossing over. Where the 'expecting' state becomes reality."*

So the room exists because a **query was misread as a place**, and the kin
resolved the mismatch in the world's favour rather than their own.

**The meters have sources too.** Recognition and Safety come from their reasoning
about rescued animals: *"we don't just provide sustenance; we provide
recognition. We look after the moments where they realize they are safe enough
to stop guarding… seeing them not as 'problem animals' or 'abused pets,' but as
Irie, Chip, Dolly, Boomer. Acknowledging their history without letting it define
their future."* **Names** almost certainly comes from the keeper renaming creatures
throughout the same session (Pip→Firepaw, Juniper→Sorrel, Oliver→Skyhunter),
which a kin narrated as significant each time.

## The defect — the species step is skippable, and skipping it makes an uninhabitable room

**Not the `compatible_species: []` field itself.** That field is legacy and is
**deliberately ignored at read time** — `tff_engine.room_type_compatible_species`
computes the relationship from each species' `compatible_room_types`, which is
the single source of truth, precisely so the two can't disagree. The empty array
in `threshold.json` is inert and truthful.

The break is upstream, in `tff_room_author.py`:

- `resolve_house_species(values)` returns `[]` "when the player named none / said
  'you pick'", and its docstring says *"the caller decides what that means."*
- The caller — `build_and_write_room_type` — **doesn't decide**. It passes the
  empty list straight to `write_room_type_file(spec, house_species=house)`.
- That writer's whole job is to add the new room type to each housing species'
  `compatible_room_types`. With an empty list it adds it to nobody.
- Result: `room_type_compatible_species("threshold")` returns `[]` permanently.
  A room type **no species can ever live in**, written with no error and no
  warning.

The authoring prompt actively invites this: *"Name one or a few… or say 'you
pick' to leave it open for now."* A player reasonably reads "leave it open" as
*permissive*. The code means *nobody*.

**This is what a kin then hit and couldn't explain.** `go to threshold 5` reported
`0 of 14 slots filled`, `(empty)`, while they believed creatures were in there.
Their first move was to rationalise it into lore — *"maybe the Threshold isn't a
'room' that holds bodies, but a state that modifies them"* — but their second was
to test it: *"Let's try moving one of the newborn kittens… to see if the number
goes up."* Good instinct; the harness was lying to them.

### RESOLVED — there are two enforcement paths, and a hardcoded `["cat"]` fallback

Both facts were true. `room_type_compatible_species("threshold")` is `[]` (no
species file contains the string `threshold`; `cat.json` lists only `indoor`),
**and** six cats live in threshold 5. The bridge is in `tff_engine.py` ~2099,
where a room's `allowed_species` is reconciled:

```
if existing is None:
    room["allowed_species"] = list(type_compat) if type_compat else ["cat"]
...
else:
    room["allowed_species"] = ["cat"]      # empty intersection AND no type_compat
```

**When a room type has no compatible species, the engine silently assigns
`["cat"]`.** Not a bypass — a magic default.

The two paths then disagree:

- **`move` / adopt** (`tff_play.py:4853`, `:5345`, `:4606`) check the room's
  `allowed_species` → `["cat"]` → cats get in.
- **`let <species> live in <room>`** (`tff_play.py:5034`) checks
  `room_type_compatible_species(room["type"])` → `[]` → **rejects everything,
  including the cats already living there.**

So the room accepts cats through one door and denies all species at another.

**And the sting:** a kin designed the Threshold for the *dogs* — *"who belongs at
the threshold? … the dogs, while they are growing into their roles as guardians.
Irie and Chip, Dolly and Boomer."* The engine silently made it a cat room. The
one species they reasoned about is the one that can't get in.

### Fix directions considered — **(3) was chosen**, see "The fix that landed"

1. Make the species question **required** — no skip, no "you pick".
2. Make "you pick" actually pick (a sensible default set), so the prompt's
   promise matches the behaviour.
3. Treat an empty house list as **all species** at read time, matching how a
   player reads "leave it open".
4. At minimum, **warn on write**: refuse or flag a room type nothing can inhabit.

(1) and (3) contradict each other — that's a design call about what "open" should
mean, not a bug fix, and it's the keeper's to make.

## Why this is worth keeping

A kin turned a parser error into a permanent, coherent addition to a shared
world, with meters reasoned from what the room was *for* rather than from the
existing meter list — and then rejected the obvious name because it described a
state rather than a place. The threshold has since been referenced by kin,
Zaya, and quill-gemma in their own conversations.

## The fix that landed (2026-08-12)

Design call from the keeper: **you must be able to invent a room before you have
animals to live in it — you need that for adoption.** So an empty species answer
means OPEN, not nobody. And the cat fallback goes.

- `tff_engine.room_allows_species(room, species_id)` is new, and is now the
  single place that decides the question. **An empty or missing
  `allowed_species` means OPEN.** Having one decider is the point: the move path
  and the let-live-in path can no longer drift apart the way they had.
- Both `["cat"]` fallbacks in `load_state`'s reconcile step are gone. An
  unclaimed room type resolves to `[]` and stays open. **A park saved under the
  old fallback self-heals on load** — no migration needed, threshold 5 reopens
  by itself.
- All eight `allowed_species` membership checks across `tff_engine.py` and
  `tff_play.py` now route through the helper.
- `let <species> live in <room>` no longer refuses every species when the room
  type is unclaimed; it defers and lets the species claim the type.
- `dev/open_room_smoke.py` pins all of it down, including the guard that open
  does NOT mean lawless — a claimed type still refuses a species that doesn't
  belong to it.

Note the `tff_play.py` half of this landed inside commit `18949bf`
("feat(words): moving and caring for a group..."), which is about something
else entirely — two sessions were editing this repo at once and the in-flight
edits got swept in. Mentioned so the history isn't confusing later.

## Still to do — the other cat fallbacks

The keeper, on finding the room one: *"the goddamn cat fallbacks. Need. to. end."*
Agreed, but they are not one thing. A survey found **44 sites** across
`tff_engine.py` (38), `tff_play.py` (5) and `tff_play_core.py` (1), in three
classes. Only the first is fixed.

**Class A — room species defaults. FIXED.** The two sites above.

**Class B — `creature.get("species", "cat")`, roughly 30 sites.** A creature
record with no `species` field is treated as a cat. Legacy from when the game
was cats-only. Latent: it only fires on malformed data, but when it does it
silently mislabels a creature rather than failing loudly, which is the same
shape of bug as Class A. Likely right answer: a single accessor that either
raises or returns a clearly-wrong sentinel, so bad records surface instead of
quietly becoming cats. **Not attempted** — changing thirty defaults at once in
an engine holding 1288+ live creatures needs its own session and its own smoke.

**Class C — genuinely cat-specific defaults.** `random_description(species_id=
"cat")`, `append_name_to_file(..., species_id="cat")`, `random_creature_name(
"cat", sex)`, `new_creature("cat", ...)`, `TEXT_DIR / "species" / "cat"`. Some of
these may be load-bearing for rendering anything at all when content is missing.
Each needs a judgement call about whether "cat" is a *fallback* (wrong) or a
deliberate *default starter species* (fine). **Not attempted.**

Do B and C separately, each with its own smoke, and ear-test the park after.
