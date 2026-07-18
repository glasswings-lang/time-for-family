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

## Per-animal files

In `user_data/text/species/<animal>/` — one folder per animal:

| File | What it controls |
|---|---|
| `names_female.txt` / `names_male.txt` | **That animal's names.** One per line. |
| `colors.txt` | Their colours. |
| `descriptions.txt` | How they're described. |
| `pet_responses.txt` | What they do when you pet them. |
| `disabilities.txt` | Traits they can be born with. |

**Name style:** each animal is set to either *whole names* (picks from your list
as-is) or *markov* (blends your names into new ones). Markov needs a **big** list
to work — with only ~18 names it keeps producing the same handful of blends. If
an animal's names feel repetitive, the fix is usually **more names**, not a
different setting.

---

## Still locked in code — tell me and I'll move any of these out

Being honest about where the walls still are, so you can find them by reading
rather than by hitting them:

- **Age words** — `baby`, `young`, `adult`, `elder`, `old`, `senior`…
- **Sex words** — `male`, `female`, `boy`, `girl`, `lady`, `gent`…
- **Mood words** — `lonely`, `sad`, `happy`, `content`, `neglected`…
- **Bond words** — the words for paired/bonded creatures.
- **"All" determiners** — `all`, `every`, `each`, `both`, `whole`, `entire`.
- **Politeness words** the parser strips — `please`, `can you`, `i want to`…
- **Walkthrough control words** — `skip`, `cancel`, `done`, `nothing`.
- **Question phrasings** — the exact shapes of "what can I adopt / build".

None of these are locked for a good reason. They're locked because writing a
list in code was the quick path when they were added. Any of them can move to a
text file the same way `everywhere.txt` just did — say which ones get in your
way and they go first.

---

## Two known traps (being fixed)

1. **Editing an animal in-game rewrites ALL of its text files.** Change one
   setting (say, name style) through the in-game editor and it rewrites that
   animal's names, colours, descriptions, pet responses and disabilities from
   whatever the running game had in memory — silently undoing hand-edits. Until
   this is fixed, **edit an animal's text files OR its in-game settings, not
   both in the same session.**
2. **A "did you mean…?" question can swallow your next command.** If the game
   asks a question and you type something unrelated, it may read it as your
   answer. Say the command again if it looks like it went somewhere odd.
