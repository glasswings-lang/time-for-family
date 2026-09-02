# Your word files

Everything in this document is a **plain text file you can edit**. No code, no
JSON, no syntax to learn beyond `one thing per line` or `your word = a thing the
game knows`. Lines starting with `#` are ignored. **Edits work on the very next
command — no restart.**

The game seeds each file the first time it needs it, then **your file wins**. If
you delete a word, it stops working. If you add one, it starts. That's the deal.

Your files live in **`user_data/text/park_words/`** and
**`user_data/text/species/<animal>/`**.

---

## The word lists

| File | What it controls | Example line |
|---|---|---|
| `park_words/actions.txt` | Your words for things you DO. Point any word at an action the game knows. | `boops = pet` |
| `park_words/meters.txt` | **Your names for care meters.** Point any food/drink/supply word at a meter. | `kibble = food`<br>`nectar = water` |
| `park_words/rooms.txt` | Your nicknames for rooms. | `the cottage = Indoor 1` |
| `park_words/room_types.txt` | Your names for KINDS of room. | `hutch = indoor` |
| `park_words/groups.txt` | Your names for groups of creatures. | `the oldies = elders` |
| `park_words/everyone.txt` | Words that mean "every creature". | `the gang` |
| `park_words/everywhere.txt` | Words that mean "in every room". | `all over the shop` |
| `park_words/newcomers.txt` | "Someone new" words, so `adopt` asks which animal. | `a wee one` |
| `park_words/create.txt` | What `make a ___` makes. | `pond = room` |
| `park_words/answers.txt` | Your yes / no words. | `mhm = yes` |
| `park_words/spellings.txt` | Little keyboard slips to mend. | `fro = for` |
| `park_words/describing.txt` | **Your words for describing creatures** — age, sex, mood, bond. | `wee ones = baby`<br>`lads = male` |
| `park_words/grouping.txt` | Words that make a group (`= all`) or get skipped (`= ignore`). | `the whole lot = all` |
| `park_words/politeness.txt` | Padding the game ignores — at the start of a command, or in an answer. | `be a dear and = command`<br>`well = answer` |
| `park_words/session_words.txt` | Your skip / cancel / done words during a walkthrough. | `nowt = skip` |
| `park_words/questions.txt` | **Your own ways of asking** — a whole phrase becomes a command. | `what critters can i get = animals` |

## Per-animal files

In `user_data/text/species/<animal>/` — one folder per animal:

| File | What it controls |
|---|---|
| `names_female.txt` / `names_male.txt` | **That animal's names.** One per line. |
| `colors.txt` | Their colours. |
| `descriptions.txt` | How they're described. |
| `pet_responses.txt` | What they do when you pet them. |
| `disabilities.txt` | Traits they can be born with. |

There are also two **shared** name files, `text/names_common_female.txt` and
`names_common_male.txt`. They're what a brand-new animal starts with if you
didn't give it names, and a last resort when one animal's own list is too short
to keep giving every newborn a name nobody else has. An animal's OWN names are
always tried first, so this never waters down a species you've named yourself.
Replace the lists wholesale if you like — the US Social Security baby-name data
is public domain and drops straight in.

**No two creatures share a name.** A newborn is never given a name someone in
the park already has (including those who've grown up and gone). If an animal's
own list is too short to manage that, the shared common names fill the gap.

**Name style:** each animal is set to either *whole names* (picks from your list
as-is) or *markov* (blends your names into new ones). Markov needs a **big** list
to work — with only ~18 names it keeps producing the same handful of blends. If
an animal's names feel repetitive, the fix is usually **more names**, not a
different setting.

---

## Asking about a room in plain words

Both of these work, and they answer **different** questions:

- *"what animals are there in the nook"* → **who lives there**
- *"what can live in the nook"* / *"what can I adopt into Glade 6"* → **what
  that room accepts**, and how much space is free

Other wordings that land: *"what's in Indoor 1"*, *"who lives in Glade 6"*,
*"what animals can I adopt into the nook"*.

---

## What's left in code, and why

Every player-facing word list is now in a file above. One thing stays:

- **The game's own built-in question shapes** (`what can I adopt`). These are
  flexible patterns that catch variations, rather than fixed phrases. Your own
  phrasings live in `questions.txt` and are checked **first**, so you can add any
  wording you like and yours wins — the built-in ones never block you.

If you hit a word you can't change, that's a bug in this list, not a fact about
the game. Say so and it moves.

---

## One known trap

**A "did you mean…?" question can swallow your next command.** If the game
If the game asks a question and you type something unrelated, it may read it as
your answer. Say the command again if it looks like it went somewhere odd.

*(Fixed 2026-07-18: editing an animal in-game used to rewrite all six of its
text files from memory, silently undoing hand-edits. An edit now only rewrites
what it actually changed, so your text-file edits are safe.)*
