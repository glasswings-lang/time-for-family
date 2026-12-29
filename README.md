# Time for Family

A cozy creature-keeping game with **no punishment in it.** You take in creatures, give them places to live, and watch them grow, bond, and have lives of their own. There's no failure state, no "collect them all," no anxiety meters going red — just a quiet little world you tend at your own pace.

Built accessibility-first, by and for a screen-reader (NVDA) player: the content is meant to be **read, not visually scanned**, and nothing yanks your focus away mid-sentence.

## What it believes

These aren't features so much as values the game is built around:

- **No debuffs, ever.** Neglect doesn't punish you. Creatures are cared for whether or not you're hovering over them.
- **No completionism.** There's no checklist of species to finish, no achievements to max. You take in who needs taking in.
- **Creatures are provided for, not owned.** Some are residents for life; others are rehabilitated and **released back to the wild as a happy ending**, not a loss.
- **Disability is represented with respect**, woven into the creatures naturally rather than as a problem to fix.
- **Cozy by default.** The relationship is "we make a good home for these beings," not "we must keep them happy or else."

The game is evolving from a "creature park" toward a fuller **wildlife sanctuary** — where you're the director making the strategic calls and NPC caregivers handle the day-to-day. That direction (and the *why* behind it) is written up in [`docs/design/sanctuary-reframe.md`](docs/design/sanctuary-reframe.md).

## Playing it

The game is text — a MUD-style command line — and there are a few ways to reach it. Pick whichever fits your setup.

**On Windows, without Python** — run `Time-for-Family-Setup.exe` and open Time for Family from the Start menu. It's the launcher described next, with everything it needs beside it. To make that installer yourself: `python installer/build_windows.py`.

**On a Mac, without Python** — unzip `Time-for-Family-Mac.zip`, move Time for Family into Applications and open it. It isn't signed by a registered developer, so the first time, macOS stops it: open System Settings, Privacy & Security, and choose Open Anyway. It's for Macs with an Apple chip, macOS 11 or later, and speaks through VoiceOver. Your parks are in your Library, under Application Support/Time for Family. To make it yourself, on a Mac: `python installer/build_mac.py`.

**On Linux** — three files, the same game in each. `time-for-family.deb` for Debian, Ubuntu, Mint and their relatives (`sudo apt install ./time-for-family.deb`), `time-for-family.rpm` for Fedora (`sudo dnf install ./time-for-family.rpm`) and openSUSE (`sudo zypper install --allow-unsigned-rpm ./time-for-family.rpm`), and `time-for-family-linux.tar.gz` for Arch and any other: unpack it and run `./time-for-family`, and it says if anything's missing. It's the same window, drawn with GTK 3, and speaks through Orca. Your parks are in `~/.local/share/time-for-family`. To make them yourself: `python3 installer/build_linux.py`.

**By launcher (easiest, screen-reader-friendly)** — a small window opens, you pick how you want to play, hit Enter, you're in:

```
python play.pyw
```

Choices are Solo (your park, this machine), Host and play (open your park to kins and friends over the network), or Join someone (play in a park someone else is hosting). Once you've got into a park, opening the game takes you straight back there; the **Change park** button in the window gets you the picker again. Hosting always asks first. Your sign-in is kept in your own folder (on Windows, `%APPDATA%\Time for Family`), so a new copy of the game still has it. This exists because meeting a black cmd prompt for a password is a miserable thing to do with a screen reader.

**By the console directly** — same in-game experience, no picker up front:

```
python tff_console.pyw
python tff_console.pyw user_data\scratch_park.json
```

A wxPython text-terminal window: one input line, one scrolling transcript, live NVDA speech, and drop-in updates from other players sharing the same park file.

**Bare REPL** — no window at all, just a terminal loop for people (or scripts) who want it that way:

```
python tff_play.py
python tff_play.py mypark.json
```

You type a command, it prints the reply, and so on until you say `quit`. This is the same text layer everything else sits on top of, and it's what AI "kin" play through in [Hearthkin](https://github.com/glasswings-lang/hearthkin) — each kin runs commands here and reads the replies back.

Sample commands, in any of them:

```
look
adopt cat
dig 50
build indoor
move Mittens to Cozy Room
care for Cozy Room
```

Unknown commands or bad arguments come back as friendly hints, never errors.

(Needs Python 3.8+ and wxPython. Save lives in `state.json` unless you pass a path.)

## Repository layout

- `play.pyw` — the accessible launcher (pick Solo / Host / Join, enter password if hosting, launch).
- `tff_console.pyw` — the play window: one-line input, scrolling transcript, NVDA speech, live multiplayer updates.
- `tff_play.py` — the text-command layer under everything (`command(save_path, text)`). Pure logic, no UI. Same interface people, kins, and scripts all drive.
- `tff_engine.py` — the game engine: creatures, rooms, ageing, pairing, the economy.
- `tff_announcements.py` — every player-facing string as an editable template.
- `tff_sound.py` — chimes and NVDA speech.
- `tff_server.py`, `tff_client.py`, `tff_feed.py` — multiplayer server, client, and the shared-park event feed.
- `tff_carer.py`, `tff_room_author.py`, `tff_species_author.py` — content-authoring helpers.
- `tff_aliases.py`, `tff_lock.py`, `tff_playlog.py` — command alias resolver, save-file lock, per-park play log.
- `assets/` — the game's content: species, room types, sounds, and the text pools (names, descriptions, disabilities, pet responses) that make each creature feel particular. All modder-editable.
- `docs/` — design notes (`design/sanctuary-reframe.md`) and the modding guide (`MODDING.md`).
- `dev/` — smoke-test scripts.
- `lib/` — small bundled helpers (e.g. the NVDA controller client — see `lib/README.md`).

## Modding

Most of what makes a creature feel like *itself* lives in editable text files under `assets/` — names, descriptions, disabilities, the things they "say." Add a species, rewrite a description, change a room recipe, all without touching code. See [`docs/MODDING.md`](docs/MODDING.md).

## Saves & privacy

Your play state (`user_data/`, `state.json`) and the large raw names source (`names_raw.csv`) are kept out of version control — they're personal and per-machine, not part of the game. A fresh clone starts with a clean slate.

## License

The game itself is dedicated to the public domain under [Creative Commons Zero 1.0 Universal](LICENSE) — do whatever you want with it.

One bundled dependency has a different license: the NVDA Controller Client DLLs in `lib/` are third-party code from NV Access (unmodified), distributed under the GNU Lesser General Public License 2.1. Full license text and attribution live in [`lib/nvdaControllerClient-license.txt`](lib/nvdaControllerClient-license.txt) and [`lib/README.md`](lib/README.md). The DLLs load dynamically and can be replaced by the user with a newer or modified build, as the LGPL requires.
