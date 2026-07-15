"""A 'fumbling kid at the park' fuzz test.

Throws thousands of messy, typo'd, half-formed, nonsense commands at
tff_play.command and checks the ONE promise the whole text layer rests on:
whatever you type, it ALWAYS answers with a friendly string -- never crashes,
never comes back empty, never dumps a giant wall. This is the safety net for a
maintainer who can't read the code: if a real (clumsy, tired, typo-prone)
player fumbles at the park, nothing should break.

Reproducible (fixed seed), runs against a throwaway park copied from assets/, so
it NEVER touches real game data. Run from project root:

    python dev/fumble_smoke.py            # default 2500 fumbles
    python dev/fumble_smoke.py 10000      # go harder

Exit 0 = nothing broke.
"""

import pathlib
import random
import shutil
import sys
import tempfile
import traceback

ROOT = pathlib.Path(__file__).resolve().parent.parent
SEED = 20260714
MAX_REPLY = 6000   # the roll-call caps should keep every reply well under this

# --- the fumbler's vocabulary -------------------------------------------- #
VERBS_REAL = ["look", "adopt", "dig", "build", "move", "care", "pet", "tend",
              "feed", "refill", "breed", "rename", "expand", "convert",
              "autobreed", "list", "show", "species", "meters", "rooms",
              "make", "remember", "help", "reload", "reset", "hold", "greet"]
# Fat-fingered / phonetic misfires -- the heart of "fumbling".
VERBS_TYPO = ["adpot", "adot", "biuld", "buld", "meove", "mvoe", "pt", "pett",
              "fdeed", "fee", "brede", "bred", "carre", "car", "lok", "loook",
              "exapnd", "rname", "meaters", "meeters", "speceis", "roomtypes",
              "mak", "make a", "care for", "move", "adopt", "build"]
NOUNS = ["cat", "cats", "dog", "fish", "glimmer", "mossling", "rabbit",
         "everyone", "all", "the elders", "the babies", "the lonely ones",
         "Indoor 1", "Outdoor 2", "Aquatic 3", "blue mountain", "nowhere",
         "the cottage", "water", "food", "the food", "grub", "dragon",
         "little ones", "the males", "indoor cats", "wibble", "browney place",
         "village", "den", "memorial", "expecting", "room types"]
PREPS = ["to", "into", "in", "for", "at", "from", "the", "a", "an", "all",
         "every", "some", "please", "me", "my", "and", "of", "with"]
NUMBERS = ["1", "2", "3", "0", "-3", "999999", "3.5", "two", "a few", "10",
           "by 8", "to 16"]
# Pure junk / edge inputs, sprinkled in so blank/emoji/punctuation get hit too.
JUNK = ["", "   ", "?", "???", "!!!", ".", "asdf", "xyzzy", "the the the",
        "\U0001F408", "cancel", "yes", "no", "you pick", "make a new room",
        "make a new critter", "what can i build", "what can i adopt",
        "a" * 300, "1 2 3 4 5", "care care care", "pet pet pet"]


def _fumble(rng):
    """Assemble one clumsy command. Weighted toward real-ish shapes (a verb
    plus some targets/filler) with typos and junk mixed in, plus a slice of
    pure edge inputs, because a real fumbler produces both."""
    roll = rng.random()
    if roll < 0.12:
        return rng.choice(JUNK)
    verb = rng.choice(VERBS_REAL if rng.random() < 0.55 else VERBS_TYPO)
    parts = [verb]
    for _ in range(rng.randint(0, 4)):
        bucket = rng.choice((NOUNS, PREPS, NUMBERS, NOUNS))  # nouns twice = heavier
        parts.append(rng.choice(bucket))
    cmd = " ".join(parts)
    if rng.random() < 0.15:            # random case chaos
        cmd = cmd.upper() if rng.random() < 0.5 else cmd.title()
    if rng.random() < 0.1:             # stray whitespace/punctuation
        cmd = "  " + cmd + rng.choice(["", "!", "?", "...", "  "])
    return cmd


def main():
    sys.path.insert(0, str(ROOT))
    iterations = int(sys.argv[1]) if len(sys.argv) > 1 else 2500

    import tff_engine
    import tff_play

    tmp = pathlib.Path(tempfile.mkdtemp(prefix="tff_fumble_"))
    try:
        ud = tmp / "user_data"
        td, ty = ud / "text", ud / "types"
        shutil.copytree(ROOT / "assets" / "types", ty)
        shutil.copytree(ROOT / "assets" / "text", td)
        tff_engine.USER_DATA_DIR = ud
        tff_engine.TEXT_DIR = td
        tff_engine.TYPES_DIR = ty
        tff_engine.SPECIES_DIR = ty / "species"
        tff_engine.ROOM_TYPES_DIR = ty / "room_types"
        tff_engine.STATE_FILE = ud / "state.json"
        tff_play._VOCAB_DIR_OVERRIDE = tmp / "park_words"
        tff_play._ALIASES_PATH_OVERRIDE = tmp / "aliases.json"
        tff_engine.load_types()
        tff_engine.load_text_assets()
        tff_engine.load_announcements(td)
        tff_play._content_loaded = True
        save = str(ud / "state.json")

        # Seed a park with real content so there's something to fumble AT
        # (rooms, creatures, a den) -- an empty park hides most code paths.
        st = tff_engine.new_state()
        inv = st.setdefault("inventory",
                            {"common": {}, "uncommon": {}, "objects": {},
                             "treasures": {}})
        for nm in tff_engine.ITEMS_COMMON:
            inv["common"][nm] = 99999
        for nm in tff_engine.ITEMS_UNCOMMON:
            inv["uncommon"][nm] = 99999
        inv["treasures"]["sea glass marble"] = {"count": 999, "description": "x"}
        tff_engine.save_state(st)
        for setup in ("build indoor", "build outdoor", "build aquatic",
                      "adopt cat", "adopt dog", "adopt fish", "breed Indoor 1"):
            tff_play.command(save, setup)

        rng = random.Random(SEED)
        crashes, empties, walls, non_str = [], [], [], []
        print("Fumbling at the park %d times (seed %d)...\n" % (iterations, SEED))
        for i in range(iterations):
            cmd = _fumble(rng)
            try:
                r = tff_play.command(save, cmd)
            except Exception:
                crashes.append((cmd, traceback.format_exc().strip().splitlines()[-1]))
                continue
            if not isinstance(r, str):
                non_str.append((cmd, type(r).__name__))
            elif not r.strip():
                empties.append((cmd, repr(r)[:50]))
            elif len(r) > MAX_REPLY:
                walls.append((cmd, len(r)))

        def report(label, items, fmt):
            print("  %-28s %d" % (label + ":", len(items)))
            for it in items[:6]:
                print("      " + fmt(it))

        print("Results after %d fumbles:\n" % iterations)
        report("crashes (raised)", crashes, lambda x: "%-40r -> %s" % (x[0][:38], x[1]))
        report("empty replies", empties, lambda x: "%r" % (x[0][:50],))
        report("non-string replies", non_str, lambda x: "%r -> %s" % (x[0][:40], x[1]))
        report("oversized replies (>%d)" % MAX_REPLY, walls,
               lambda x: "%r -> %d chars" % (x[0][:40], x[1]))

        broke = crashes or empties or non_str or walls
        print("\n" + "=" * 52)
        if broke:
            print("SOMETHING BROKE -- the fumbler found a hole (see above).")
            sys.exit(1)
        print("NOTHING BROKE -- %d fumbles, every one got a friendly reply." % iterations)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
