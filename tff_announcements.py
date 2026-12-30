"""
Time for Family -- announcement templates + the formatter that fills them.

Every player-visible line the game speaks (NVDA), shows in the status bar,
or writes to the activity log flows through format_announcement(event_id,
**kwargs) here. DEFAULT_ANNOUNCEMENTS holds what the park says. A keeper who
wants a line said differently puts just that line in
user_data/text/announcements.txt; the game never writes its own lines there.
No imports, no engine dependency -- load_announcements takes the text directory
as an argument so this file stays standalone.

Shared-shelf rule: ANNOUNCEMENTS is the one live dict both the engine and the
UI read. Refill it IN PLACE (.clear()/.update()), never rebind it.
"""

# ===== Configurable announcement templates =====
# Every player-visible announcement the game makes (NVDA speech + status
# bar + activity log) flows through format_announcement(event_id, **kwargs)
# below. These are the texts. A line in user_data/text/announcements.txt
# replaces just that one.
#
# Until 22 Dec 2026 the game also poured a copy of all of these into that file,
# kept a second copy to compare it with, and rewrote both on every start. The
# keeper had never changed a line of it: "I wish we'd never pulled words out."
#
# Template syntax: Python str.format. Use {placeholder_name} for runtime
# values; the migration sites pass these as kwargs. Each event's
# placeholders are documented in the comments above the entry in the
# default file we write.
DEFAULT_ANNOUNCEMENTS = {
    # Welcome and time controls
    "welcome_home": "Welcome home.",
    "new_game_started": "Park reset. Welcome home.",
    "reset_confirm":
        "This will WIPE your whole park - every creature, room, and item - and "
        "start over empty. I'll keep a copy of the old park first, so it isn't "
        "gone for good. If you're sure, say: reset confirm.",
    "reset_done_kept":
        "Your park has been reset - it's empty now. The old park is saved next "
        "to it as '{backup}', so nothing is lost. Say 'adopt <species>' to "
        "begin again.",
    "reset_done":
        "Your park has been reset - it's empty now. Say 'adopt <species>' to "
        "begin again.",
    "time_paused":
        "Time is paused. Nothing ages, drains, or breeds until you say "
        "'resume'.",
    "time_resumed": "Time is moving again.",
    "time_already_paused": "Already paused.",
    "time_already_running": "Time's already running.",
    "sounds_muted": "Sounds muted.",
    "sounds_unmuted": "Sounds unmuted.",
    "auto_breeding_off": "Auto-breeding off.",
    "auto_breeding_on": (
        "Auto-breeding on. Eligible pairs will breed on their own; "
        "you'll still get the babies dialog when one's ready."
    ),

    # Pair formation
    # Asked last in the make-a-room walkthrough. The old wxPython editor had a
    # "Build recipe" box with a picker per ingredient; it went with that window
    # and the typing version never grew a replacement, so every custom room
    # type silently got the same four materials and there was no way -- at
    # creation OR afterwards -- to choose.
    "make_room_ask_recipe":
        "Last one: what does it take to build? Something like 'moss 5, "
        "dewdrop 4, pinecone 2', and I'll ask if there's more -- or say 'skip' for the usual sticks and "
        "leaves.",
    "make_room_recipe_unknown":
        "I don't know of '{item}' to build with. Say 'items' to see what "
        "there is to dig up.",
    "make_room_recipe_unknown_near":
        "I don't know of '{item}' to build with. Did you mean '{near}'? You "
        "can dig for it in the park.",
    "make_room_recipe_empty":
        "Tell me what it takes, like 'moss 5, dewdrop 4' -- or say 'skip' to "
        "use the usual sticks and leaves.",
    # The park's own dials. Every one of these could be turned in the retired
    # wxPython Settings dialog; nothing replaced it, so they became unreachable
    # and -- worse -- unreadable, which is why the header and the value wording
    # matter as much as the change itself.
    "critter_bad_duration": "Try a length of time, like '2 hours' or '3 days'.",
    "status_need": "{label}: {state}.",
    # `check my rules` -- reading a keeper's own rule files back and
    # saying what is wrong. Every one of these is rewordable, like
    # everything else the park says.
    "check_rules_all_well":
        "I read {count} of your rule files and they all look right to me.",
    "check_rules_header":
        "I read {count} of your rule files. {bad} of them have something to put right:",
    "check_rules_problem": "{where}: {what} {fix}",
    "check_rules_bad_duration": "I don't know how long that is.",
    "check_rules_moments_file": "moments",
    # The three rungs for PETTING. Every other need writes its own words
    # in its species' needs.txt; petting is synthesised for every species,
    # so its words live here where one edit reaches the whole park. The
    # park-wide fallback in needs_words.txt could not serve: those are
    # stubs meant to be completed by a label ("low on water"), and read as
    # a sentence with a hole in it on their own.
    # Deliberately NOT conjugated. "{action}ting" was the first draft and it
    # gives "Mistting" for a snail and "Leave giftsting" for a brownie -- the
    # same trap the past-tense work already fell into and solved with three
    # layers. The care word on its own reads fine as a label ("Pet: really
    # wanting a fuss") and needs no grammar, so it does without.
    "need_affection_label": "{action}",
    "need_affection_full": "content and well-loved",
    "need_affection_low": "after a bit of attention",
    "need_affection_empty": "really wanting a fuss",
    "need_tended": "{done} {who}.",
    "need_nobody": "No one in {room} needs that doing.",
    "need_nowhere":
        "Go into a room first -- say 'go to <room>' and then try again.",
    "need_and_more": " and {n} more",
    "make_species_ask_needs": "Do they need anything else, besides a fuss? Like a bath, or a song, or time in the sun. What's one thing? Or say 'nothing'.",
    "critter_life_pace_note": " (and the park's own pace makes all of it "
                              "{pace}x {direction})",
    "settings_header": "The park's settings:",
    "settings_header_all": "The park's settings",
    "settings_how_to_change_all": "Say 'change <the one you mean>' -- like 'change how fast life goes' -- and I'll ask what it should be.",
    "settings_how_to_change": "Say 'settings all' for the rest, or 'change "
                              "<the one you mean>'.",
    # A paging word said when no long list is open. Four wrong answers used to
    # come out here instead, the worst of them offering to learn 'more' as a
    # misspelling of 'move'.
    "paging_nothing_open": "There's no list open just now -- '{word}' is for "
                           "when I've shown you a long one and there's more "
                           "of it.",
    "settings_ask": "{thing}: right now it's {current}. What should it be?",
    # A partial dial name that fits more than one. Asks rather than guessing,
    # and rather than dead-ending on "that isn't a critter".
    "settings_which": "Which one do you mean — {options}?",
    "settings_changed": "Right -- {thing} is now {value}.",
    "settings_left": "Left it as it was.",
    "settings_need_value": "Tell me what it should be.",
    "settings_bad_duration": "Try a length of time, like '3 days' or '20 minutes'.",
    "settings_bad_number": "Try a number -- like '5%' for a chance, or '2'.",
    "settings_bad_chance": "A chance goes from 0% to 100% -- try something in between.",
    "settings_bad_count": "That can't be less than 0.",
    "teach_setting_done": "Got it -- '{word}' now means {thing}. Change it with: change {word} to <what you want>.",
    "teach_noise_done": "Got it -- '{word}' now means {thing}. Quiet it with: mute {word}, or {word} off.",
    "mute_which": "Which would you like to quiet -- {options}?",
    "unmute_which": "Which would you like to hear again -- {options}?",
    "mute_unknown": "I can quiet {options} -- not '{what}'.",
    "others_muted": "Quiet on what other keepers do -- it still shows in the transcript, it just won't speak or chime.",
    "others_unmuted": "You'll hear what other keepers do again.",
    "teach_setting_already": "You've already taught me that -- '{word}' means {thing}.",
    "teach_setting_taken": "'{word}' already means something else here. Pick another word for {thing}.",
    "settings_bad_onoff": "Say 'on' or 'off'.",
    "setting_value_on": "on",
    "setting_value_off": "off",
    "settings_bad_scale": "That has to be more than 0. Bigger is slower: 2 is "
                          "twice as slow as 1, and 0.5 is twice as fast.",
    "pair_formed_one": "{cat_a_name} and {cat_b_name} have become a pair in {room_name}.",
    # Friendship is the gentler thing that happens between two creatures who
    # simply live together -- any age, any sex, related or not. It was computed
    # from the start and never spoken; the wording is deliberately quieter than
    # a pair forming, because it happens far more often.
    "friendship_formed_one": "{cat_a_name} and {cat_b_name} have become friends in {room_name}.",
    "friendship_formed_many": "New friendships: {friend_descriptions}.",
    "pair_formed_many": "New pairs formed: {pair_descriptions}.",
    "emote_with_more": (
        "I know '{token}' — a bare '{token}' works. I just don't know what to "
        "do with the rest of '{line}'. If you'd like it to reach them, say: "
        "teach {phrase} = pet."),
    "unteachable_word": (
        "'{token}' is one of the little joining words every command is built "
        "from, so I can't learn it as a command of its own. I didn't understand "
        "'{line}'. Say 'help' for what I do know."),
    "here_entered_with": "You step into {room_name}, where {name} is.",
    "ambiguous_which": "Which {kind} did you mean - {options}? Say it again naming just one.",
    "ambiguous_or_all": "Or say 'all' for every one.",
    "make_species_already_have": "You already have {plural} -- so this will be a new KIND of animal, and I'll tell you what {critter} is at each step so you only have to say what's different. Nothing about {plural} changes. (If you just wanted more of them, say 'cancel' then 'adopt {critter}'.)",
    "make_species_based_current": "(For {critter} right now, that's {current}.)",
    "needs_room": "In {room}, you can type:\n{list}\n'care' does a little of all of these at once.",
    "needs_one_row": "  {word} {name}: {need}, {state}.",
    "needs_species_row": "  {word}: {need}. It lasts {time}.",
    "needs_species_taught": "  {word}: {need}. Do this a few times and they've learned it for good.",
    "edit_list_first": "{whose} don't have any yet. What's the first one?",
    "edit_walk_add": "What would you like to add?",
    "edit_walk_which": "Which one? If they have numbers, the number will do.",
    "edit_walk_instead": "What should it be, instead of {old}?",
    "edit_walk_maybe": "Would you like me to add '{new}'?",
    "need_ask_what": "What's something they need? Like a bath, or a song, or time in the sun.",
    "need_ask_what_short": "What would you call it, in a word or two?",
    "need_ask_word": "What do you do for their {need}? Finish this: I ... them. Like 'I brush them', or 'I sing to them'.",
    "need_ask_runs_out": "Does it wear off, so you do it again another day? Or do they learn it, and keep it?",
    "need_ask_time": "How long until they need it again? Like 6 hours, or 2 days.",
    "need_ask_or_learn": "Or say they learn it, and keep it.",
    "need_ask_name": "What would you like to call it?",
    "need_ask_more": "What else do they need? Or say that's all.",
    "edit_menu_part": "Which bit? {options}?",
    "word_or": "or",
    "need_called_fuss": "A fuss",
    # Changing one thing in a list, while editing.
    "edit_need_row": "For {need}, you {word} them. It lasts {time}.",
    "edit_need_row_taught": "For {need}, you {word} them. Once they've learned it, they keep it.",
    "edit_needs_ask": "{whose} need {needs}. Which one would you like to change? Or you can add a new one, or take one away.",
    "edit_did": "{what} Anything else you'd like to change?",
    "edit_changed": "It's {new} now, instead of {old}.",
    "edit_added": "I added {what}.",
    "edit_removed": "I took away {what}.",
    "edit_list_ask": "{whose}. {thing}, right now: {items}.{more}\nWould you like to add one, take one away, or change one?",
    "edit_list_more": "\nAnd {n} more. Say 'next' to hear them.",
    "edit_need_which": "Would you like to change what you do, how long it lasts, who needs it, or what it's called? Or take it away?",
    "edit_one_missing": "I couldn't find '{word}' in there. Which one did you mean?",
    "edit_one_last": "That's the only one they have, so I'll keep it. You could add another first, or change it.",
    # A word that already has a job can't be given another.
    "word_taken_command": "'{word}' already does something here. Say 'help {word}' to hear what.",
    "word_taken_need": "'{word}' is already how you look after {kinds}. Say 'needs {kind}' to hear more.",
    "word_taken_fuss": "'{word}' is already a way to give any animal a fuss.",
    "teach_already_fuss": "It already does. {why}",
    "word_taken_meter": "'{word}' is already how you top up {meter} in a room.",
    "word_taken_taught": "'{word}' already means '{means}', because somebody taught me that. If you'd like it for this instead, say 'forget {word}' first.",
    "teach_taken": "I can't teach that one. {why} Pick another word for '{means}'.",
    "teach_longer_kept": "{words} still does what it did before.",
    "need_word_taken": "I can't use '{word}' for {need}. {why} What else could you call it?",
    "word_job_fuss": "how you give them a fuss",
    "word_job_need": "what you do for their {need}",
    "word_job_same": "It's already {job}.",
    "check_rules_two_jobs": "{where}: '{word}' is the word for {needs}. Each should have its own. Say 'edit {where} what they need' to change it.",
    "care_word_taken": "I can't use that word. {why} What else could you call it? (Or 'you pick' for petting.)",
    "check_rules_taught_unused": "You taught me that '{word}' means '{means}', but it can't. {why} Say 'forget {word}' to clear it.",
    "check_rules_need_word": "{where}: the word for {need} can't be used. {why} Say 'edit {where}' to pick another.",
    "need_phrase_low": "running low on {need}",
    "need_phrase_empty": "out of {need}",
    "needs_room_none": "Nothing's wanting in {room} just now.",
    "needs_nowhere": "Step into a room first -- say 'go to <room>' -- and 'needs' will tell you what wants doing in there.",
    "needs_species": "{critter} need looking after like this. Go to them, and type:\n{list}",
    "needs_species_none": "{critter} don't need anything looking after beyond your company.",
    "make_species_named_lead": "{a} {name}! Making a new kind of animal.",
    "here_entered_area": "You head over to {area}, and into {room_name}.",
    "here_area_all_empty": "{area} is all empty just now — {rooms}. Say 'go to' one of them by name, or 'rooms' to hear the whole park.",
    "ambiguous_count": "({count} match '{word}'.)",
    "away_header": "While you were away:",
    "away_births":
        "While you were away, {n} {word} born: {names}.",
    "pair_formed_offline_one": (
        "While you were away, {cat_a_name} and {cat_b_name} became a pair in {room_name}."
    ),
    "pair_formed_offline_many": "While you were away, new pairs formed: {pair_descriptions}.",

    # On-launch summary of pairs currently expecting (fired by
    # _announce_expecting_on_launch). {parts} is the rendered count
    # phrase, e.g. "3 pairs are expecting".
    "expecting_on_launch_summary": "Newborns: {parts}.",

    # Gestation events. Fired when a pair conceives but the babies
    # haven't been born yet — species with `gestation_seconds` > 0
    # wait this long between conception and birth. The "_one" /
    # "_many" / "_offline_*" pattern matches the auto-breeding family
    # and lets NVDA see one aggregated message rather than
    # per-conception lines if multiple rooms conceive in the same tick.
    # `breed_conceived` was removed here, deliberately, rather than left to sit.
    # It was a sentence PER PAIR -- "Pair 3 in living room is expecting, a
    # litter of cats arrives in 40 minutes" -- and the manual breed reply
    # stopped saying it on purpose: in a real park that built a 600-character
    # line spoken in one breath, which is the wall the roll-call cap exists to
    # stop. What replaced it aggregates ("living room is expecting"), so this
    # was superseded, not stranded, and nothing was ever going to call it again.
    # Kept out of the orphan pile for the same reason the pile is pinned rather
    # than deleted: a line in the file a person opens to reword the park's words
    # should DO something when they reword it.
    # The timing it carried is the one thing worth keeping, and it belongs in
    # the `expecting` list, which is asked for rather than pushed.
    # NOTE for anyone editing near here: `auto_breed_conceived_one` and its
    # three siblings CONTAIN this key as a substring. Match whole keys.
    # No pair number in these. A pair id is bookkeeping -- you cannot type it,
    # pet it, or move it -- and naming an animal by a number reads like a
    # clipboard in a park whose whole register is warm. The room and the kind
    # of animal are what a person can act on.
    "auto_breed_conceived_one": (
        "Auto-breeding: a {species_word_plural} pair in {room_name} is "
        "expecting — a {litter_label} arrives in {gestation}."
    ),
    "auto_breed_conceived_many": (
        "Auto-breeding: some pairs are expecting — {summary}."
    ),
    # The two `_offline_` variants of the above were removed, not wired. What
    # was actually missing offline was BIRTHS: auto-breeding's catch-up settles
    # its own records, so `_offline_births` -- the key the away report reads --
    # came back empty whenever auto-breeding was on, and a park you returned to
    # was simply fuller with nothing said. Those litters now join the other
    # births in `away_births`, which names the babies. Names are the thing you
    # can go and find; "pair 3 started expecting" is neither news you can act on
    # nor a sentence anyone wants read to them on opening the game.
    "expecting_no_room_one": (
        "No room has space for {who}'s {species_word} baby in "
        "{room_name}. Build or expand before the {litter_label} "
        "arrives{gestation}."
    ),
    "expecting_no_room_many": (
        "Some expecting pairs have no room for their babies — "
        "{summary}. Build or expand before they arrive."
    ),
    # Three `auto_breed_village_birth*` lines lived here and are gone. The
    # village breeds nothing: it is a permanent home for those who can't return
    # to the wild and for old ones who'd rather stay, and `auto_breed_village`
    # is a documented no-op kept only as a stable seam for its callers. So
    # these could never fire again -- dead by design rather than waiting on
    # wiring, which is the whole distinction the orphan pile is pinned to make.
    #
    # The den still needs its own words and has them, below and in the away
    # report: the den is the overflow nursery for litters a room had no space
    # for, which is a real thing that really happens, unlike a village birth.
    # Den homecoming — a litter grew up and the family dispersed.
    "den_young_to_wild_one": (
        "{name} the {species_word} grew up at {den_name} and set off into the "
        "wild to live their own life."
    ),
    "den_young_to_wild_many": (
        "Grown young left {den_name} for the wild: {names}."
    ),
    "den_young_to_village_one": (
        "{name} the {species_word} grew up at {den_name} and has settled in "
        "{village_name}."
    ),
    "den_young_to_village_many": (
        "Grown young settled in {village_name} from {den_name}: {names}."
    ),
    # Den keep-cue — a newborn had no room and is waiting at the den. Fired once
    # when they arrive: build/expand a room and welcome them in to keep them,
    # else they'll head off into the wild once they grow up.
    "den_young_ready_one": (
        "{name} the {species_word} was born with no room to spare and is "
        "waiting at {den_name}. Build or expand a room and welcome them in to "
        "keep them — otherwise they'll head off into the wild once they grow up."
    ),
    "den_young_ready_many": (
        "New little ones had no room and are waiting at {den_name}: {names}"
        "\nMake space (build or expand a room) and welcome them in to keep "
        "them, or they'll head off into the wild once they grow up."
    ),

    # Meter status changes
    "meter_low_one": "{meter} is getting low in {room_name}.",
    "meter_low_many": "Meters getting low — {summary}.",
    "meter_low_returning_one": "While you were away, {meter} ran low in {room_name}.",
    "meter_low_returning_many": "While you were away, meters ran low — {summary}.",
    "meter_refilled": "Topped up {meter} in {place}.",
    "meters_all_refilled": "Refilled all care in {room_name}.",

    # Pet / care actions
    "pet_with_response": "{response} Affection now {affection_pct}%.",
    "pet_no_response": "{care} {name}. Affection now {affection_pct}%.",
    "pet_everyone_done": "In {room_name}: {lead}{reactions}.",
    "pet_everyone_empty": "No one to pet in {room_name} yet.",
    "pet_den_done": "Gave the family at {den_name} some love — {n} little one{s}.",
    "pet_den_empty": "No family at {den_name} to visit right now.",

    # Selection prompts and small UI feedback
    "select_creature": "Select a creature first.",
    "select_species": "Select a {species_label} first.",

    # Moves
    "creature_moved": "{name} moved to {room_name}.",

    # Park / dig -- the five GUI-era dig messages that lived here were
    # retired 2026-08-14. The text game's dig speaks through dig_report_one /
    # _many and friends further down; these five were a second copy of the
    # same event, registered alongside rather than reused, and two of them
    # (dig_nothing, dig_no_left) were near-namesakes of the live ones. What
    # they DID say that the batch rewrite had stopped saying -- which find was
    # a treasure, and what it was -- is back, as dig_found_treasure.
    #
    # dig_found_object joined them in retirement 2026-08-19: objects stopped
    # getting a line of their own (they are already in the tally, and a line
    # each made a 100-dig report a second pass over the same haul). Left
    # registered it would have been a line you can edit that does nothing --
    # the exact shape orphan_messages_smoke exists to stop growing.

    # Build
    "build_no_type": "No room type selected.",
    "build_failed_missing":
        "Can't build {kind_phrase} yet - you {reason}. (Full recipe: "
        "{recipe}.) Dig in the park to gather materials.",
    "build_failed":
        "Couldn't build the {type_name} - something was missing at the "
        "last moment.",
    "build_success":
        "Built {room_name} ({kind_phrase} room, {slots} slots). It can "
        "house: {species}. Move a creature in with: move <creature> to "
        "{room_name}.",

    # Breeding (manual)
    "breed_no_pairs":
        "There are no breeding pairs here yet. You need an adult male and "
        "female of the same species in this room.",
    "breed_all_young":
        "The creatures here are still too young to breed.",
    "breed_all_old":
        "The pairs here are past breeding age now - they've earned a "
        "peaceful retirement. For more litters here, bring in some younger "
        "ones.",
    # Standing OUT in the park. Distinct from breed_group_elsewhere,
    # which is for standing IN a room while they are in another --
    # reusing that key here made a silent duplicate, and the later
    # definition in a dict literal simply wins.
    "breed_group_from_park":
        "You're out in the park. To breed {label}, go to {rooms} and say "
        "'breed' once you're there.",
    "breed_still_bonding": (
        "{cat_a_name} and {cat_b_name} are still bonding — "
        "about {remaining} until they pair. "
        "They'll pair on their own; come back then."
    ),
    "breed_still_growing": (
        "{cat_a_name} and {cat_b_name} are still growing up — "
        "about {remaining} until they're old enough to start bonding."
    ),
    "breed_all_resting_one": (
        "Pair {pair_id} is resting after a recent {litter_label} — "
        "ready to try again in {remaining}."
    ),
    "breed_all_resting_many":
        "The breeding pairs here are resting after a recent litter - "
        "they'll be ready to try again after their cooldown.",
    "breed_low_care":
        "The care meters here are too low to breed - care for the room "
        "first, then try again.",
    "breed_no_litter":
        "The pairs here tried but none caught this time - it's a chance, "
        "not a wait, so you can try again right away. Petting them helps: "
        "a beloved pair catches more often.",
    # The vague twins of breed_still_bonding / breed_still_growing. Those two
    # name the pair and the wait; these are what the room says when the engine
    # can't work out which couple is closest, so they can't be the same line.
    "breed_all_still_bonding":
        "A male and female here are still bonding - give them a little "
        "longer and they'll pair up.",
    "breed_all_still_growing":
        "The only possible couple here is still growing up - they'll be old "
        "enough to bond soon.",
    "breed_failed_here":
        "Couldn't breed here ({reason}).",

    # ---- Building, rooms and converting (text layer) ----
    "build_no_such_type":
        "There's no room type called '{token}'. Available types: {types}.",
    "convert_no_such_type":
        "There's no room type called '{token}'. Types: {types}.",
    "convert_already":
        "{room_name} is already {kind_phrase} room.",
    "convert_no_species_left":
        "Converting {room_name} to {kind} would leave it with no species "
        "allowed, so I didn't.",
    "convert_failed":
        "Couldn't convert {room_name} ({reason}).",
    "convert_moved_out":
        " Moved out (didn't fit the new type): {names}.",
    "room_is_full_build_another":
        "{room_name} is full ({slots} slots). Free a slot or build another "
        "room.",
    "expand_already_that_big":
        "{room_name} already holds {count} - no need to expand.",
    "room_can_house":
        "{room_name} can house: {species}. {count} free slot{s} right now. "
        "Welcome a pair with 'adopt {one} into {room_name}'.",
    "room_takes_nobody":
        "{room_name} doesn't take any animals yet -- no species is set up to "
        "live in a {kind} room.",
    "room_types_build_hint":
        "Build one with 'build <kind>' (dig for the materials first).",

    # Renaming + village move
    "creature_renamed": "{old_name} is now {new_name}.",
    "creature_renamed_saved": (
        "{old_name} is now {new_name}. Added {new_name} to your "
        "{sex_word} {species_word} names list."
    ),
    "creature_to_village": (
        "{name} has gone to live in {village_name}. "
        "You can visit them any time."
    ),
    "creature_came_home": "{name} has come back home to {room_name}.",

    # Life-stage milestones — fire the moment a creature crosses each
    # threshold. Aggregated singular/plural variants follow the same
    # pattern as wild emigration to avoid NVDA-flooding a player whose
    # whole starter cohort hits a stage in the same offline window.
    # "Decided to stay" — when a creature's affection crosses the high
    # threshold, they commit to your home as theirs. Mechanically they
    # become exempt from the wild emigration roll (forever), but the
    # framing is the creature's choice, not the player's. Also fires
    # singular/plural and offline variants for NVDA tidiness.
    "creature_settled_one": "{name} has decided this is home.",
    "creature_settled_many": "Some have decided this is home: {names}.",
    "creature_settled_offline_one": (
        "While you were away, {name} decided this is home."
    ),
    "creature_settled_offline_many": (
        "While you were away, some decided this is home: {names}."
    ),

    # The wild — auto-emigration of retired healthy creatures, plus the
    # sanctuary-move for retired disabled creatures. Singular and plural
    # variants so a single check that retires several doesn't flood NVDA
    # with one line per name.
    "wild_emigration_one": "{name} has gone to live in the wild.",
    "wild_emigration_many": (
        "Some have gone to live in the wild: {names}."
    ),
    "sanctuary_arrival_one": (
        "{name} has retired to {village_name} for good."
    ),
    "sanctuary_arrival_many": (
        "Some have retired to {village_name} for good: {names}."
    ),
    # The multiplayer server's own voice in the shared feed -- both the AUTHOR
    # name that fronts each world-event line, and the arrival TEXT posted when
    # new little ones are born. Both were hard-coded 'the sanctuary' in
    # tff_server.py before the file surfacing.
    "world_voice_name": "the sanctuary",
    "world_voice_arrival": "New little one(s) arrived — {arrivals}.",

    # A single creature's status line (composed piece by piece in the engine's
    # _status_line_for). Each piece is its OWN announcement so an operator can
    # reword or blank any one of them independently -- blanking a line drops
    # that piece from the status line entirely (format_announcement returns ""
    # for a blanked template). The whole line appears under 'look Pebble' and
    # the like -- one of the most-viewed messages in the game.
    "status_age_just_born": "Age: just born.",
    "status_age": "Age: {age}.",
    "status_still_young": "Still young: can pair or breed in {remaining}.",
    "status_elder_retired": "{stage}. Retired from breeding.",
    "status_beloved": "Beloved (high affection).",
    # The 'personality' block (colour / description / disability) inside the
    # single-creature look, and the fallback when nothing's stamped.

    # The compact 'rooms' / bare 'look' overview, composed line by line. Each
    # piece is its own key so an operator can reword the header, the per-room
    # line, or drop the footer entirely without touching Python. Very high
    # visibility -- the player sees this every time they type 'look'.
    "rooms_overview_none":
        "No rooms yet. Dig for materials, then 'build indoor'.",
    # The last line of an animal's profile, and the tail on a species list
    # that ran long. Both were built with % in tff_play_catalogs and so were
    # words nobody could reword -- on a screen the keeper reads constantly.
    "species_profile_footer":
        "Say 'adopt {name}' to welcome a pair, or 'edit {name}' to change "
        "how they're written.",
    "species_list_and_more":
        ", and {n} more (say 'animals' to hear them all)",
    # `backups` -- what copies of this park exist, in words. Written after a
    # real park was lost and the keeper could not tell one .bak from another:
    # "it's a fucking mess in there. I can't even figure out what's what."
    # `restore` -- putting one of those copies back. Never without keeping
    # what was there: the whole reason this exists is that a park was lost,
    # and a rescue that can itself lose one is not a rescue.
    # Said once, on the first turn after the park could not be read. The
    # copy is already kept by then (tff_engine.load_state); this is the park
    # telling you, instead of leaving you to find an empty park yourself.
    "setting_value_beside_park": "beside your park",
    "settings_bad_folder":
        "I couldn't use that folder: {reason}. The copies are still "
        "going beside your park.",
    "save_was_unreadable":
        "I couldn't read your park when I opened it, so I've started a "
        "fresh one and kept the old file as {kept}. Say 'backups' to see "
        "what copies you have, or 'bring back' to put one back.",
    "nickname_forgotten":
        "Forgotten. \"{nickname}\" doesn't mean {room} any more.",
    "leave_what":
        "Just say 'leave' to step out of here. I don't know what you'd like"
        " with {what}.",
    "pause_what":
        "The only thing I can pause is time, for the whole park. Say "
        "'pause' for that.",
    "remove_kept":
        "Okay -- it stays.",
    "edit_carry_on":
        "Now, where were we: go on with your answer, or say 'done'.",
    "edit_room_for_anybody":
        "Anybody can live in a {room} just now. Who is it for? Say one, and"
        " it's only for them.",
    "edit_name_taken":
        "There's already one called that.",
    "need_name_taken":
        "They already have one called that. What else could you call it?",
    "make_room_unknown_animal":
        "I don't know any {who}. Your animals are: {options}. Who should "
        "live there? (Or 'you pick', for anybody.)",
    "breed_some_in_den":
        "There was no room for {names}, so they're waiting in {den}.",
    "build_spent_treasure":
        "It took a treasure: {thing}.",
    "remove_kept_things":
        "And what you'd put in it: {things}.",
    "expand_any_common":
        "More space takes any common things you have, not one kind. Say "
        "'expand {room}' and I'll use what there's plenty of.",
    "needs_room_row":
        "  {word}: {who}.",
    "name_is_a_place":
        "'{name}' is somewhere in the park already. Pick something else.",
    "setting_nobody_uses":
        "Every kind you have has its own answer for that, though, so "
        "nothing changes yet. Say '{how}' to change one kind.",
    "adopt_none":
        "That would be nobody. Say 'adopt cat' for a pair, or a number, "
        "like 'adopt 3 cats'.",
    "group_name_unknown":
        "I don't know who {who} is, so I haven't done anything yet. Say it "
        "again with the right name, or without them.",
    "joined_unknown":
        "I don't know how to do '{part}', so I haven't done any of that "
        "yet. Say it again without that bit, or another way.",
    "need_ask_stage":
        "Do they all need it, or only at one stage: {names}?",
    "stage_for":
        "{name} for {time}",
    "stage_end_wild":
        "they may leave for the wild",
    "stage_name_short":
        "What would you call that stage, in a word or two?",
    "stage_name_taken":
        "They already have a stage called {name}. What else could you call "
        "it?",
    "stage_name_a_word":
        "{name} already means something when you're choosing animals. What "
        "else could you call it?",
    "stage_end_stay":
        "they stay like that",
    "word_then":
        ", then ",
    "stages_no_babies":
        "None of those can have babies, so there won't ever be any.",
    "stage_babies":
        " (when they can have babies)",
    "stage_end_same":
        "round to {name} again",
    "stage_end_new":
        "somebody new, starting as {name}",
    "stage_ask_name":
        "What would you like to call it?",
    "stage_ask_where":
        "Which one does it come after? There's {names}. Or say it's first.",
    "stage_ask_same":
        "When it goes round again, is it the same one, or is it somebody "
        "new?",
    "need_ask_time_plain":
        "How long, would you say? Like 6 hours, or 2 days.",
    "stage_next_is":
        "{next} comes after {name}. You can add another one after {name}, "
        "or take {next} away.",
    "stage_which_part":
        "For {name}, would you like to change what it's called, how long it "
        "lasts, whether they're tucked away, whether they have babies then, "
        "whether they need their mother, or what comes next? Or take it away?",
    "word_to":
        " to ",
    "stage_moved":
        "{names} went from {path}.",
    "away_stages":
        "While you were away: {what}",
    "stage_after":
        "{name}, after {was}",
    "stage_anew":
        "Somebody new, where a life came to its end: {names}.",
    "edit_stages_ask":
        "{whose}. Their life goes: {life}. Which stage would you like to "
        "change? Or you can add a new one, or take one away.",
    "stages_now":
        "So their life goes: {life}.",
    "edit_need_only":
        "Only in the {stage} stage.",
    "stage_ask_time":
        "How long does the {name} stage last? Like 2 hours, or 3 days. Or "
        "say it's for the rest of their life.",
    "stage_ask_babies":
        "Can they have babies in the {name} stage? Yes or no.",
    "stage_ask_mother":
        "Do they still need their mother in the {name} stage? Yes, no, or "
        "for how long.",
    "stage_ask_next":
        "What comes after the {name} stage? Tell me what the next stage is "
        "called. Or say one they've already been, to go round again. Or say"
        " they stay like that, or that they leave for the wild.",
    "stage_removed":
        "I took away {old}. Anybody in that stage is in the {new} stage "
        "now. ",
    "stage_needs_gone":
        " Only that stage needed {needs}, so that's gone too.",
    "stage_ask_back":
        "Back to which one? There's {names}.",
    "people_password":
        "This is {name}'s password:\n{password}\nI'll only say it once, so "
        "put it where it's needed now. For one of your kin, that's the "
        "password box in their park settings. If it's yours, close the "
        "game and come in again with it. If it's lost, say 'new "
        "password for {name}'.",
    "people_owner":
        "{name}: the owner. You can do everything.",
    "people_owner_only":
        "Only {owner} can do that, because it's about who can come in.",
    "people_is_you":
        "That's you. You can always come in, and do everything.",
    "people_already":
        "{name} can come in already. If the password is lost, say 'new "
        "password for {name}'.",
    "people_shared_on":
        "The shared password still works, for anybody who has it. Say 'turn"
        " the shared password off' when everybody has their own.",
    "people_shared_off":
        "The shared password is off.",
    "people_stopped":
        "{name} can't come in any more. If you change your mind, say 'let "
        "{name} in'.",
    "people_now_can":
        "{name} can {what} now.",
    "people_now_cannot":
        "{name} can't {what} now.",
    "people_out":
        "{name}: can't come in.",
    "people_row":
        "{name}: can come in{and_may}.{waiting}",
    "people_stopped_shared":
        "The shared password still works, though, so they could come in "
        "with that under another name. To stop that, say 'turn the shared "
        "password off'.",
    "people_may":
        ", and can {what}",
    "people_waiting":
        " Hasn't used their own password yet.",
    "not_yours":
        "That's something only some people can do here. The park's owner "
        "can let you.",
    "dig_most_at_once":
        "That's {n}, the most this park digs at once. "
        "To lift that: 'change digs at once to 0'.",
    "edit_which_room":
        "Which one? Say 'edit' and its name. Your rooms are: {options}.",
    "report_ask":
        "What went wrong? Say it in your own words, or say cancel.",
    "report_show":
        "This would go on a public page anybody can read:\n\n{report}\n\nSend "
        "it? Say yes or no, or type anything else to add it.",
    "report_sent":
        "Sent. Thank you, that helps.",
    "report_kept":
        "I couldn't get it through just now. I've kept it, and it'll go with "
        "your next report.",
    "report_dropped":
        "All right, nothing was sent.",
    "stage_ask_tucked":
        "In the {name} stage, are they out in the world, or tucked away, "
        "like an egg or a cocoon or a seed?",
    "stage_tucked":
        " (tucked away)",
    "tucked_company":
        "You stay close by for a while. {what}",
    "room_tucked":
        "Tucked away: {what}.",
    "tucked_news":
        "Something new. {what}",
    "tucked_named":
        "{names} in {stage}",
    "tucked_some":
        "{n} {kind} {stage}",
    "tucked_where":
        "Tucked away in {place}: {what}.",
    "tucked_when":
        " (about {time} to go)",
    "tucked_waiting":
        " (waiting for somewhere to live)",
    "tucked_safe":
        "a safe place",
    "tucked_soon":
        "a minute",
    "word_twins":
        "twins",
    "word_triplets":
        "triplets",
    "word_quadruplets":
        "quadruplets",
    "born_together":
        "{names} are {twins}",
    "born_together_news":
        "{who}.",
    "born_together_more":
        "; and {n} more like them",
    "edit_hint_birth_most":
        "Try a number, like 2 for twins or 3 for triplets.",
    "word_from_one_birth":
        "all {n} from one birth",
    "save_opened_a_copy":
        "I couldn't read your park when I opened it, so I've opened the newest "
        "good copy, from {when}. Anything after that is missing. I kept the "
        "one I couldn't read, as {kept}.",
    "restore_which":
        "Bring back which copy? Say its number, like 'bring back 2', or the "
        "date. What you have:",
    "restore_no_match":
        "I couldn't find a copy from '{typed}'. What you have:",
    "restore_several":
        "More than one copy matches '{typed}'. Which number?",
    "restore_done":
        "Put back the copy from {when} - {rooms} {roomword}, {animals} "
        "{animalword}{village}. I kept what was here first, as {kept}.",
    "restore_unreadable":
        "The copy from {when} can't be read, so I haven't touched your park.",
    "restore_failed":
        "I couldn't put that copy back, so nothing has changed. ({reason})",
    "backups_none":
        "No copies of this park yet. One is kept whenever you say 'reset', "
        "and whenever the park finds a save it can't read.",
    "backups_header": "Copies of your park, newest first ({count}):",
    "backups_row":
        "  {num}. {when} - {rooms} {roomword}, {animals} {animalword}{village}",
    "backups_village": ", {n} in {village_name}",
    "backups_unreadable_row":
        "  {num}. {when} - this one can't be read either",
    "backups_and_more": "  ...and {n} more.",
    "rooms_overview_header": "Rooms ({count}):",
    "rooms_overview_title": "Rooms",
    "rooms_overview_expecting_when":
        "Expecting: {n} {pairword} going to have babies - the first in about "
        "{remaining}.",
    "rooms_overview_expecting_now":
        "Expecting: {n} {pairword} due any moment now.",
    "breed_resting_when":
        "The pairs here are resting after a recent litter - the first is ready "
        "again in about {remaining}.",
    "rooms_overview_expecting":
        "Expecting: {n} {pairword} going to have babies soon.",
    "rooms_overview_room":
        "  - {name} ({type}) - {filled}/{cap}: {residents}",
    "rooms_overview_room_lonely": " - {lonely} feeling lonely",
    "rooms_overview_attention":
        "Could use a hand when you're passing: {where}.",
    "rooms_overview_village_one": "  - {place} - 1 resident",
    "rooms_overview_village_many":
        "  - {place} - {count} residents",
    "rooms_overview_den_one": "  - {place} - 1 growing up",
    "rooms_overview_den_many":
        "  - {place} - {count} growing up",
    "rooms_overview_footer":
        "(Say 'list {room}' or 'look at {room}' to see who's inside.)",

    # Adopt replies -- refusals and the welcome message. Very high traffic
    # (every adopt bounces off one of these); each is its own announcement so
    # an operator can reword any single case without touching the others.
    "adopt_no_room_called":
        "There's no room called '{into}'. Build one first (try 'make a new "
        "room'), then adopt {word_pl} into it.",
    "adopt_room_species_wrong":
        "{room_name} doesn't accept {word_pl}. Adopt them into a "
        "{word}-friendly room, or make one just for them.",
    "adopt_room_full_one":
        "{room_name} only has 1 free slot -- a pair needs two. Expand it "
        "('expand {room_name} by 2') or free a slot.",
    "adopt_room_full_none":
        "{room_name} is full -- a pair needs two free slots. Expand it "
        "('expand {room_name} by 2') or free two slots.",
    "adopt_welcomed":
        "Welcomed {names} - a pair of {word_pl} - into {room_name}. They've "
        "got a home from the moment they arrived.",
    "adopt_welcomed_some":
        "Welcomed {names} - {what} - into {room_name}, with a home from the "
        "moment of arriving.",
    "adopt_how_many": "{n} {sex}{kind}",
    "adopt_room_too_small":
        "{room_name} has {free} free, and that's {n} {word_pl}. Expand it "
        "('expand {room_name} by {more}'), or adopt fewer.",
    "move_group_elsewhere":
        "{label}: none of them are here in {here}. They're in {rooms}. Go "
        "there first, or say 'move {label_low} in the park to {dest}'.",
    "need_dym":
        "There's nobody called '{token}' in here. Did you mean {options}? Say "
        "yes, or name the one you mean.",
    "need_not_here":
        "There's nobody called '{token}' in {room}. Say 'list' to hear who's "
        "here.",
    "edit_now_family_mult": "{n} times as often",
    "edit_hint_family_mult":
        "Try a number, like '3' for three times as often, or '1' for no "
        "difference.",
    "adopt_no_space_here":
        "There's no room with space for {n} {word_pl} yet. Make room "
        "-- expand a {word}-friendly room, free up a couple of slots, or "
        "dig in the park and build another -- then adopt them into the "
        "space you've readied.",
    "adopt_no_home_ready":
        "You don't have a home ready for {word_pl} yet. Adopting is about "
        "preparing a space and then welcoming someone into it: dig in the "
        "park for materials (try 'dig 50'), build a {word}-friendly room, "
        "then 'adopt {species}' to welcome a pair into it.",
    "adopt_room_species_letlive":
        "{room_name} isn't set up for {word_pl} yet -- but it could be. Say "
        "'let {word_pl} live in {room_name}', then adopt them.",

    # 'Let ... live' -- widening a room's guest list so a species is welcome
    # there (it places no animals; that's adopt). See let_live() in tff_play.
    "letlive_done":
        "Done -- {word_pl} can live in {room_name} now. Welcome a pair with "
        "'adopt {word}'.",
    "letlive_already":
        "{word_pl} can already live in {room_name}. Welcome a pair with 'adopt "
        "{word}'.",
    "letlive_wrong_type":
        "{room_name} is {a_type}, and {word_pl} can't live in that kind of "
        "room. {word_cap} belong in {good}. Try 'make a room' to build one just "
        "for them.",
    "letlive_no_room":
        "Which room should {word_pl} be able to live in? Name it, like 'let "
        "{word_pl} live in Indoor 1' -- or 'make a room' to build them one.",
    "letlive_which_species":
        "Which animal should be able to live there? Name one, like 'let mice "
        "live in {room}'.",
    "letlive_no_change":
        "Nothing changed -- {word_pl} couldn't be added to {room_name} just "
        "now.",
    "move_room_species_letlive":
        "{room_name} isn't set up for {word_pl} yet -- but it could be. Say "
        "'let {word_pl} live in {room_name}', then move them in.",
    "move_room_species_wrong":
        "{room_name} doesn't accept {word_pl}. Try a room that does, or build "
        "one.",

    # The memorial: who someone belonged to, remembered after they leave.
    "memorial_title":
        "In memory -- grown up and off to live wild, with fondness:",
    "memorial_title_search": "In memory -- matching '{query}'",
    "memorial_empty":
        "No one's headed off to the wild yet -- everyone who's ever lived here "
        "is still here.",
    "memorial_no_match":
        "No one in the memorial matches '{query}'. Say 'memorial' on its own "
        "to look through everyone.",
    "memorial_gift": "who you gave the {thing} to",
    "memorial_close": "who was never far from {who}",

    # The bond -- what a creature is to ONE keeper. Permanent, only ever grows,
    # and always said in words rather than a percentage: a number invites
    # completing it, a word invites noticing.
    "bond_now_beloved": " {name} is {word} to you now.",
    "care_others_settle": "{lead}, and {n} others settle in around you",
    "rooms_overview_empty": "  - and {n} empty {word}: {names}",
    "care_now_beloved": " {who} {verb} beloved now!",
    "care_now_beloved_many": " {who} and {n} others are beloved now!",
    "care_no_longer_lonely": " {who} {verb} settled now.",
    "care_no_longer_lonely_many":
        " {who} and {n} others are settled now.",
    "group_filter_unknown":
        "I couldn't tell what '{token}' means in that group. You can pick "
        "by age (baby / adult / elder), sex (male / female), mood (lonely), "
        "colour (grey / white), "
        "species (cats / rabbits), or a room's name.",
    "bond_deepened": " You and {name} are {word} now.",
    "bond_first_touch": " {name} is getting to know you.",
    "bond_line": "You and {name}: {word}.",

    # Giving a dug-up thing to a creature. A gift is permanent, belongs to that
    # creature, and remembers who gave it.
    "give_given": "You give {name} the {thing}. {desc} It's theirs now.",
    "give_last_one": " That was your last {thing}.",
    # A room can KEEP a thing (2026-09-01). The first brick under rooms being
    # places rather than concepts: somewhere for a thing to be that is not your
    # pockets. Putting one down does nothing mechanical -- it is remembered,
    # and the room says so.
    "keep_kept": "You put the {thing} in {room}. {desc}",
    "keep_placed":
        "You put the {thing} {relation} the {holder}, in {room}. {desc}",
    "keep_spot_taken":
        "The {holder} has already got the {things} {relation} it. You could "
        "put the {thing} {free} it instead, or just in {room}.",
    "keep_nothing_to_keep":
        "You haven't got anything to put down yet - dig in the park and see "
        "what turns up.",
    "keep_no_such_thing":
        "You haven't got {thing} to put down. You have: {things}.",
    "keep_none_left":
        "You've no {thing} left to put down.",
    "keep_no_such_room": "I couldn't find a room called '{room}'.",
    "keep_things_more":
        "{things}, and {n} more - say 'things' to see them all",
    "take_no_such_thing": "I can't find {thing} anywhere. You have: {things}.",
    "say_keep_syntax":
        "Say: keep <thing> in <room>. For example: keep the toy mouse in the "
        "nook. Say 'things' to see what you have.",
    # ...and hand it back. Symmetric add/remove is a rule here: a room you can
    # put things into and never take them out of is a trap, not a place.
    "take_taken": "You pick the {thing} up from {room}.",
    "take_room_empty": "There's nothing in {room} to pick up.",
    "take_not_in_room":
        "There's no {thing} in {room}. In there: {things}.",
    "say_take_syntax":
        "Say: take <thing> from <room>. For example: take the toy mouse from "
        "the nook.",
    # What a room is holding, said in ONE line however many things there are.
    # A line per object is a wall of text and a flooded screen-reader queue.
    "room_things": "In here: {things}.",
    "room_thing_placed": "{thing} {relation} the {holder}",
    "room_things_more": "{things} and {n} more",
    "say_give_syntax":
        "Say: give <thing> to <creature>. For example: give the toy mouse to "
        "Mittens. Say 'things' to see what you have.",
    "give_nothing_to_give":
        "You haven't got anything to give yet — dig in the park and see what "
        "turns up.",
    "give_no_such_thing":
        "You haven't got {thing} to give. You have: {things}.",
    "give_none_left": "You've no {thing} left to give.",
    "give_no_such_creature": "There's no one here called '{name}'.",
    "dym_gift":
        "You haven't got '{token}'. Did you mean {options}? Say yes, or name "
        "the one you mean.",
    "things_title": "What you have. You could give any of it to someone:",
    "gifts_held": "Gifts: {gifts}.",

    # Who a creature has with them, on the single-creature view. One line,
    # aggregated, however many companions -- a line each would flood a screen
    # reader in a big room.
    "company_here": "Here with them: {who}.",

    # 'bonds' -- the same knowledge, said once for a whole place instead of one
    # creature at a time. In a room it draws the shape; out in the park it names
    # who is on their own AND where their people are, so the answer comes with
    # something you can do about it.
    "bonds_title": "{place} -- who's with whom.",
    "bonds_pairs": "Together here: {pairs}.",
    "bonds_pairs_more": "...and {n} more pairs.",
    "bonds_company": "{n} of the {total} here have someone they know nearby.",
    "bonds_alone_here": "On their own here: {names}.",
    "bonds_alone_more": "...and {n} more.",
    "bonds_nobody_alone": "Nobody here is on their own.",
    "bonds_empty": "There's nobody in {place} yet.",
    "bonds_park_empty": "There's nobody in the park yet.",
    "bonds_park_none": "Everyone in the park has someone with them.",
    "bonds_park_title": "{n} on their own right now:",
    "bonds_alone_remedy": "{name}, in {place} -- {who}.",
    "bonds_alone_no_kin": "{name}, in {place} -- nobody they know yet.",
    "bonds_park_more": "...and {n} more on their own.",
    "bonds_no_such_place":
        "There's no place called '{name}'. Say 'rooms' to hear them, or just "
        "'bonds' for the whole park.",

    # An emote -- a purr, a smile, a yawn. Changes nothing; answered warmly
    # rather than with "I don't know that word".
    "emote_ack": "*{emote}* — the park is warmer for it.",
    "emote_ack_here": "*{emote}* — {room_name} feels cosier for it.",

    # 'You are here' -- stepping into / out of rooms, and saying where you are.
    "here_entered": "You step into {room_name}.",
    "here_entered_park": "You head out into the park.",
    "dig_not_in_park":
        "Digging happens out in the park. Say 'go to the park' first, then dig.",
    "build_not_in_park":
        "Rooms are built out in the park. Say 'go to the park' first, then "
        "build.",
    "here_left":
        "You step back out to the park, leaving {room_name}. A bare 'look' now "
        "shows the whole park again.",
    "here_already_park":
        "You're already out in the park. Step into a room with 'go to <room>'.",
    "here_where_room":
        "You're in {room_name}. Say 'leave' to step back out to the park.",
    "here_where_park":
        "You're out in the park. Step into a room with 'go to <room>' -- then a "
        "bare 'look' shows just that room.",
    "here_go_where":
        "Go where? Your rooms are: {options} (or 'go to the village' / 'go "
        "to the den'). Try 'go to {first}'.",
    "here_go_none":
        "There are no rooms to step into yet -- dig for materials and build one "
        "first.",
    "here_go_no_room":
        "There's no room called '{room}'. Say 'rooms' to hear them, or 'make a "
        "room' to build one.",
    "care_here_park":
        "No need to tend the whole park at once any more. Step into a room -- "
        "'go to <room>' -- and a plain '{verb}' tends just that room. Or 'look "
        "park' to see them all.",
    "care_den_no_meters":
        "{place} has no care meters -- the little ones just need your company. "
        "Try 'pet' to give them some.",
    "care_den_empty":
        "{place} is empty just now -- no little ones to pet.",
    "care_den_done": "In {place}: {reactions}.{beloved}",
    "den_countdown": " — about {remaining} to give them a room",
    "den_countdown_ready":
        " — ready to head out; make them a room to keep them",

    # Round D: high-frequency raw returns collected in one pass. All were
    # 'return "..."' in Python before; each is its own key so an operator can
    # reword any single one. Grouped loosely by verb.
    #   Dig
    "dig_no_digs_left":
        "No digs left for today - the ground needs to rest. Try again later.",
    "dig_nothing_found": "nothing this time",
    "dig_report_one": "Dug 1 time and found: {haul}.",
    "dig_report_many": "Dug {digs_done} times and found: {haul}.",
    # One entry in that haul list. It was built in code as "{n} {name}", which
    # both kept it out of your hands and said "2 acorn"; the name is pluralised
    # through park_words/plurals.txt now, same as everywhere else.
    "dig_haul_entry": "{n} {name}",
    # A treasure and an object carry a description; a common item does not.
    # do_dig has always handed all three back and the batch report used to
    # flatten them together, so turning up a treasure read exactly like turning
    # up an acorn. These say which was which, and what it was.
    "dig_found_treasure": "You found a treasure: {name} — {description}",
    "dig_found_more": "...and {n} more worth a look.",
    #   Refill / meters
    "refill_no_meters": "There are no care meters to top up yet.",
    "refill_meters_list": "The meters you can top up are: {names}.",
    "refill_no_rooms":
        "There are no rooms to refill yet -- build one first.",
    "room_is_full": "That room is full.",
    #   Named views + catalogs (empty states)
    "no_pairs_expecting": "No pairs are expecting right now.",
    "list_no_rooms":
        "There aren't any rooms yet -- dig for materials and build one.",
    "catalog_no_animals": "There are no animals to adopt yet.",
    "catalog_no_room_types": "No room types are loaded.",
    "catalog_no_meters":
        "No care meters are defined on any room type.",
    "blurb_nothing_yet":
        "Nothing yet -- we're just getting started.",
    #   Name / rename edge cases
    "name_blank": "A name can't be blank.",
    "rename_need_new_name":
        "What should the new name be? Say: rename <creature> to <new name>.",
    #   Learn-a-word / forget-a-word syntax help
    "teach_syntax":
        "Say: teach <word> = <a verb or animal I know>.",
    "forget_syntax": "Say: forget <word>.",
    #   Session / walkthrough drops
    "edit_no_changes": "Okay -- no changes made.",
    "walkthrough_left":
        "Okay -- I've left those questions. Nothing had been answered yet.",
    "edit_left": "Okay -- I've left those questions.",
    # Half-made animals and rooms, kept until somebody discards them.
    "walkthrough_kept":
        "Okay -- I've put {name} aside, with everything answered so far. Say "
        "'carry on with {short}' to go on with it, or 'discard {short}' to "
        "throw it away.",
    "draft_an_animal": "an animal",
    "draft_a_room": "a kind of room",
    "draft_no_name": "{a_kind} with no name yet",
    "draft_same_name":
        "There's a half-made {name} already. Say 'cancel', then 'carry on "
        "with {name}', to go on with that one. Or give this one another name.",
    "draft_discarded":
        "Thrown away: {name}, with {n} answered. It can't be brought back.",
    "draft_nothing_to_discard":
        "Stopped. There was nothing answered yet to throw away.",
    "unfinished_none":
        "Nothing's half-made just now. Say 'make a new critter' or 'make a "
        "new room' to start one.",
    "unfinished_row":
        "{name} ({kind}): {done} of {total} questions answered{by}",
    "unfinished_by": ", by {who}",
    "unfinished_list":
        "Not finished yet:\n{rows}\nSay 'carry on with {name}' to go on with "
        "one, or 'discard {name}' to throw it away. Anyone can.",
    "unfinished_which": "Which one? Not finished yet: {names}.",
    "carry_on_took_over":
        "{who} was answering for the {name}; it's yours now.",
    "walkthrough_recap_room": "Here's what we have so far:\n{answers}",
    "village_villagers_added": "Added {count} {species_word} to {village_name}: {names}.",
    "village_renamed":
        "Renamed {old_name} to {new_name}. (That's its real name, so "
        "everyone sees it. You can still say '{word}'.)",

    # Elder production
    "elders_produced": "Elders produced: {summary}.",
    "elders_produced_offline": "While you were away, elders produced: {summary}.",

    # Room edit (each is one part of a composite save announcement —
    # blank a line to drop it from the announcement).
    "room_edit_renamed":
        "Renamed {old_name} to {new_name}. (That's the room's real name, "
        "so everyone sees it. To give it a name only YOU use, say: "
        "remember {new_name} as <your name for it>.)",
    "room_edit_type_changed":
        "Converted {room_name} to {kind_phrase} room.",
    "room_edit_allowed_changed": "Updated allowed species.",
    "room_edit_creatures_moved": "Moved {names} to {village_name}.",

    # Birth-placement composites — each is one part of the composite
    # message that fires when babies are born and placed into rooms.
    "birth_kept_in_room": "Welcomed {names} into {room_name}.",
    "birth_spilled_full": "{names} went to {room_name} ({primary_name} was full).",
    "birth_spilled_denies": "{names} went to {room_name} ({primary_name} doesn't allow {species_word}).",
    # No room had space for the newborn(s) -> they wait at the den until you
    # make room to keep them (see den_young_ready). Overflow goes here now, not
    # the village. The old birth_to_village_* keys are kept below as dead
    # defaults so a modder's customised file still loads.
    "birth_to_den": "{names} had no room and are waiting at {den_name} — make space to keep them, or they'll head to the wild once grown.",
    "birth_to_village_no_space": "{names} went to {village_name} (no rooms had a free slot for {species_word}).",
    "birth_to_village_no_room": "{names} went to {village_name} (no rooms allow {species_word}).",

    # Slot expansion
    "slot_added_commons": "Added a slot to {room_name} (now {total}). Used {used}.",
    # The tail on a part-finished expand. It was glued onto the end of the
    # reply in code, so it was the one half of that sentence nobody could
    # reword -- and running short is the ordinary case, not a rare one.
    "expand_ran_short":
        " (that used up your common items after {n}; dig for more to keep "
        "going)",
    # 'expand all' / 'expand all aviary' -- growing every room at once.
    "expand_all_done": "Grew {n} room{s}: {rooms}.",
    "expand_all_stopped": "Then it stopped: {why}",
    "expand_all_no_such_kind":
        "There's no kind of room called '{token}'. Say 'expand all' for every "
        "room, or name a kind you have.",
    "expand_all_none_of_kind":
        "You don't have any {kind} rooms to expand.",
    "expand_not_enough_commons":
        "Adding a slot to {room} costs {cost} common items, and you don't have "
        "enough. Dig in the park for more.{alt}",
    "expand_pay_another_way":
        " You could spend {options} instead -- say 'expand {room} with a "
        "treasure'.",
    "expand_no_collectibles":
        "You haven't found any {label}s yet -- they turn up while digging in "
        "the park. Adding a slot with common items works too.",
    "expand_which_collectible":
        "A few match '{typed}': {options}. Name just one.",
    "expand_no_such_collectible":
        "You don't have '{typed}'. You have: {options}.",
    "slot_added_collectibles":
        "Added {n} slots to {room_name} (now {total}). Spent {n} {label}s: "
        "{names}.{short}",
    "expand_collectibles_ran_out":
        " (that used up your {label}s after {n}; there are more to find while "
        "digging)",
    "expand_already_big_enough":
        "{room} already holds {n} -- no need to expand.",
    "expand_collectible_gone":
        "You don't have a {label} called '{name}' any more.",
    "slot_added_treasure": (
        "Added a slot to {room_name} (now {total}). "
        "Spent treasure: {treasure_name}."
    ),
    "slot_added_object": (
        "Added a slot to {room_name} (now {total}). "
        "Spent object: {object_name}."
    ),

    # Mod menu — species
    "species_added": "Species added.",
    "species_added_with_seed": (
        "Species added. A starter pair of {plural} is in {village_name} — "
        "open the 'Go to' picker and switch to {village_name} to bring "
        "them home."
    ),
    "species_pair_welcomed_to_room": (
        "A pair of {plural} has settled into {room_name} — they're home."
    ),
    "species_saved": "Species saved.",
    "species_deleted": "Species deleted.",
    "species_deleted_with_purge": (
        "Species '{name}' deleted. {n} creature(s) of this species "
        "were removed from your save."
    ),

    # Mod menu — room types
    "room_type_added":
        "Done -- the {kind} is a room you can build now, a home for "
        "{species}. Say 'build {kind_lower}' to raise one (dig for "
        "materials first if you're short).",
    "room_type_saved": "Room type saved.",
    "room_type_deleted": "Room type deleted.",
    "room_type_deleted_with_purge": "Room type deleted ({n} room(s) removed).",

    # Settings
    "settings_saved": "Settings saved.",
    "announcements_saved": "Announcements saved.",

    # Ambient observations — fired during quiet stretches. The {moment}
    # placeholder is one line, picked at random from
    # assets/text/ambient.txt. Modders can wrap or re-frame it (e.g.
    # "Ambient: {moment}") by editing this template.
    "ambient_moment": "{moment}",

    # Tools menu toggle for ambient.
    "ambient_on": "Ambient observations on.",
    "ambient_off": "Ambient observations off.",

    # ---- "Make a new animal" walkthrough (text layer) ----
    # The questions the game asks, one at a time, when you invent a species.
    # No placeholders -- plain prompts you can reword freely. (The colours
    # question is lightly rewritten to name the animal's plural when you've
    # already given a name; reword it however you like, that's cosmetic.)
    "make_species_ask_name":
        "Lovely -- let's make a new animal. What's it called? You can give me "
        "the plural too, like 'bunny / bunnies'. (Say 'cancel' any time to stop.)",
    "make_species_ask_about":
        "Now tell me what they ARE -- this is what someone reads when they "
        "look the animal up, before they've ever seen one. Write as much as "
        "you like: the shape of them, how they move, what it's like to be "
        "near one. ('Long and ribbon-like, almost a sea snake, trailing faint "
        "light as it swims.') Or say 'you pick'.",
    "make_species_ask_colors":
        "What colours do they come in? Like 'brown', or 'brown, white, grey'. "
        "I'll ask if there are more. (Or say 'you pick'.)",
    "make_species_ask_description":
        "What are they like, and what do they look like? Anything for their "
        "profile -- 'soft and quick, with big dark eyes', 'trails little "
        "sparks when it runs'. Tell me one, and I'll ask if there's another. "
        "Each of them gets one of these. (Or say 'you pick'.)",
    "make_species_ask_room":
        "Where do they live -- indoors, outdoors, an aviary, the water, or a "
        "forest glade? Tell me one, and I'll ask if there's another.",
    "make_species_ask_care": "How do you give them a fuss? Finish this: I ... them. Like 'I pet them', 'I hug them', or 'I sit by them'. Or say 'you pick'.",
    "make_species_ask_growth":
        "Roughly how fast do they grow up -- fast, normal, or slow? (Or 'you "
        "pick'.)",
    "make_species_ask_names":
        "Give me a couple of names they might have, like 'Hoot, Luna', and I'll "
        "ask if there are more -- or say 'you pick' and I'll borrow some. If you'd like different "
        "names for boys and girls, say so: 'Luna, Willow for girls; Hoot, "
        "Barnaby for boys'.",
    "make_species_ask_litter":
        "How many babies do they usually have at once? A number, a range like "
        "'1 to 4', or 'you pick'.",
    "make_species_ask_babies_word":
        "What do you call their babies all together -- a litter, a clutch, a "
        "brood? (Or 'you pick' for 'litter'.)",
    "make_species_ask_reactions":
        "What do they do when you say hello to them? Like '*hoots softly and "
        "blinks at you*'. Tell me one, and I'll ask if there's another. (Or "
        "'you pick'.)",
    "make_species_ask_disabilities":
        "This one's optional: are some of them born with something "
        "that makes life a bit different -- cloudy eyes, a wing that doesn't "
        "fold right? Tell me one, in your own words, and I'll ask if there's "
        "another. They'll be part of who those ones are, not something to "
        "fix. (Or say 'none'.)",
    "make_species_more_disabilities":
        "Is there another one? Say it, or say that's all.",
    "need_learning": "{need}: {state}.",
    "train_nothing": "Nobody in {room} has anything to learn.",
    "dym_piece_of_a_word":
        "I don't know '{token}' on its own. Did you mean {options}? Say yes, "
        "or say which.",
    "make_species_ask_name_style":
        "Should they use the whole names you gave -- or blend those into new "
        "made-up ones in the same style, once the written ones are taken? Say "
        "'whole names' or 'blended names'. (Or 'you pick'.)",
    "make_species_ask_sex_words":
        "What do you call the two sexes -- 'hen, rooster'? 'doe, buck'? "
        "'girl, boy'? Female first. (Or 'you pick'.)",
    "make_species_ask_meter_draw":
        "How much of a room's care do they use up? 1 is an ordinary appetite, "
        "0.5 is half as much, 3 is three times as much. (Or 'you pick'.)",
    "make_species_ask_stages":
        "Now the stages of their life, one at a time. What are they called when "
        "they've just been born? Like baby, or egg, or caterpillar. (Or 'you "
        "pick', and they'll be a baby, then an adult, then an elder.)",
    "make_species_ask_gestation":
        "How long are they expecting, before a litter arrives? Like "
        "'30 minutes'. (Or 'you pick'.)",
    "make_species_ask_breed_cooldown":
        "How long do they rest between litters? Like '4 hours'. "
        "(Or 'you pick'.)",
    "make_species_ask_birth_most":
        "And what's the most that can come in one birth, or one egg? 2 is twins, "
        "3 is triplets, and so on. (Or 'you pick' for twins.)",
    "make_species_ask_twins":
        "How often do they have twins? A percent like '10', or 0 for never. "
        "(Or 'you pick'.)",
    "make_species_ask_affection_bonus":
        "Does being well loved give them bigger litters? Say how many extra "
        "babies a fully-petted pair can add -- 0 means affection makes no "
        "difference either way. (Or 'you pick'.)",
    "make_species_ask_condition_bonus":
        "And does a well-kept room give them bigger litters? Again, how many "
        "extra babies -- 0 means it makes no difference. (Or 'you pick'.)",
    "make_species_ask_disability_chance":
        "How often is one of them born with something from that list? A "
        "percent like '8', or 0 for never. (Or 'you pick'.)",
    "make_species_ask_disability_family":
        "Last one. If two from the same family have babies together, should "
        "that be more likely? Say how many times as often, like '3', or '1' "
        "for no difference. (Or 'you pick'.)",
    "make_species_retry":
        "{hint} (Or 'you pick' to leave it be, or 'back'.)",
    "make_species_name_shared":
        "Just so you know: there's already someone here called {name}, and they keep their name. Saying '{name}' still means them; '{plural}' and 'the {plural}' mean the new kind.",

    # ---- Renaming (text layer) ----
    # These eight were plain strings in tff_play until 2026-08-09: the park
    # said them daily and there was nowhere to reword them. Wording is
    # unchanged from the code it came from, deliberately -- moving a line into
    # this file should not also quietly change what the park says.
    "rename_name_is_little_word":
        "'{name}' is only a little word like 'the', so nothing could tell who "
        "you meant. Pick something with a bit more to it.",
    "rename_room_name_taken":
        "There's already a room called {name}. Two things with one name makes "
        "every command ambiguous -- pick another.",
    "rename_creature_name_taken":
        "There's already someone called {name} here. Pick another so commands "
        "stay unambiguous.",
    "rename_ask_new_name":
        "What should the new name be? Say: rename {name} to <new name>.",
    "rename_rooms_too":
        " I can rename rooms too — yours are: {rooms}. (For a name only YOU "
        "use: remember <room> as <your name for it>.)",
    "rename_one_of_several":
        "Renamed one of the {count} creatures called {old_name} to "
        "{new_name}. {left} still {shares} that name — say it again to rename "
        "the next one.",

    # ---- Moving creatures about (text layer) ----
    # Same story as the renaming lines above: plain strings until 2026-08-09,
    # said daily, nowhere to reword them. Wording unchanged from the code.
    "move_none_needed":
        "No one needed moving -- they're already in {place}.",
    "move_group_done":
        "Moved {names} to {place}.",
    "move_group_no_room":
        "No room for {names} -- {place} is full.",
    "move_group_wrong_species":
        "{place} doesn't accept {names}.",
    "move_group_failed":
        "Couldn't move {names}.",
    "move_no_such_room":
        "There's no room called '{token}'. Build one first, or move to "
        "'village'.",
    "move_already_there":
        "{name} is already in {room_name}.",
    "move_welcomed_in":
        "Welcomed {name} from {place} into {room_name}.",
    "move_still_nursing":
        "{name} is a baby still nursing - move its mother instead and the "
        "baby comes along.",
    "move_failed":
        "Couldn't move {name} ({reason}).",

    # ---- Caring: meters topped up, animals petted (text layer) ----
    # The lines a keeper reads more than any others, and until 2026-08-09 the
    # only ones they could not touch. Wording unchanged from the code.
    "care_group_not_rooms":
        "That's a set of creatures, not rooms — nothing to refill. Use 'pet' "
        "to give them affection, or 'care' to do both.",
    "care_group_meters_done":
        "Refilled all the care meters in {names}.",
    "care_meter_topped_up_everywhere":
        "Topped up {meter} in all {count} rooms that have one — {places}.",
    "care_meter_full_now":
        "Topped up {meter} in {room_name} — it's full now.",
    "care_room_no_meters":
        "{room_name} has no care meters to refill.",
    "care_room_nothing_yet":
        "{room_name} has nothing to care for yet.",
    "care_was_lonely_beat":
        " They'd clearly been craving the company.",
    "care_meters_none_yet":
        "No care meters to check yet — build a room and its meters (food, "
        "water, and so on) show up here.",

    # ---- "Make a new room" walkthrough (text layer) ----
    "make_room_ask_name":
        "A new kind of room! What's it called? Like 'grotto' or 'glimmer pool'. "
        "(Say 'cancel' any time to stop.)",
    "make_room_ask_species":
        "Which animals live here? Like 'glimmer', or 'fish, snail', and I'll "
        "ask if there's another -- or say 'you pick' and it's open to everybody, "
        "so you can build it now and decide who lives there later.",
    "make_room_ask_meters":
        "And what do you look after in here? Like 'food', or 'spring, forage', "
        "and I'll ask if there's another -- or say 'you pick' for food and "
        "water.",

    # ---- "Did you mean?" / "I don't know that word" (text layer) ----
    # The gentle nudges the game gives when you typo a word. Every one is
    # yours to reword. {token} is the word you typed; {suggest} is the single
    # closest known word; {options} is a short list of the closest matches.
    "dym_verb":
        "I don't know the word '{token}' yet -- did you mean '{suggest}'? Say "
        "yes (or the right word) and I'll remember it.",
    "dym_verb_list":
        "I don't know the word '{token}' yet. A few I do: {options}. Say 'help' "
        "for all of them, 'help <word>' for one -- or teach me yours: "
        "teach {token} = <a word I know>.",
    "dym_species":
        "I don't know '{token}' yet -- did you mean '{suggest}'? Say yes (or "
        "the right animal) and I'll remember it.",
    "dym_species_list":
        "I don't know '{token}' yet. My animals are: {options}. Tell me which "
        "one '{token}' is and I'll remember it.",
    # Verb-neutral: this fires on a LOOK as well as a fill, and promising to
    # "top it up" when someone only asked to LOOK at a meter reads as the game
    # about to do something they didn't ask for.
    "dym_meter":
        "I couldn't find a meter called '{token}'. Did you mean {options}? Say "
        "yes, or name the one you mean.",
    "dym_meter_none":
        "I couldn't find a meter called '{token}'. {hint}",
    "dym_creature":
        "I couldn't find '{token}'. Did you mean {options}? Say yes, or name "
        "the one you mean.",
    "dym_room":
        "There's no room called '{token}'. Did you mean {options}? Say yes, or "
        "name the one you mean.",
    "dym_group":
        "I couldn't tell what '{token}' means. Did you mean {options}? Say "
        "yes, or name the one you mean.",
    "dym_group_filter":
        "I couldn't tell what '{token}' means in that group. Did you mean "
        "{options}? Say yes, or name the one you mean.",
    "care_room_elsewhere":
        "{room_name} is somewhere else -- go there first ('go to {room_name}') "
        "and a plain '{verb}' tends it.",
    "breed_group_elsewhere":
        "None of {label} are here in {here}. Step into the room they're in and "
        "say 'breed'.",
    "help_no_such_word":
        "I don't have any help on '{word}'. Say 'help' on its own for what there "
        "is.",
    "teach_refused":
        "I can't make '{word}' mean something -- it's one of the little joining "
        "words every command is built from ('the', 'a', 'to'), so teaching it "
        "would break the rest. Pick a word you'd only ever use on purpose.",
    "make_unknown_thing":
        "I don't know what a '{thing}' is yet. If it's a kind of room, add a "
        "line to create.txt saying: {thing} = room. If it's an animal: "
        "{thing} = animal. Or say 'make a new room' / 'make a new critter' and "
        "I'll ask from there.",

    # ---- "I don't understand you" misses (text layer) ----
    # The words the game says when it can't find what you meant -- the gentlest
    # words of all, so reword them however feels kind. {token}/{text} is what you
    # typed; {options} is a short list; {hint} is the 'you can: ...' line.
    "miss_actions_hint":
        "You can: look, adopt <animal>, care for <room>, move <creature> to "
        "<room>. Say 'help' for everything I do, 'help <word>' for one of "
        "them, or teach me your own: teach <your word> = <a word I know>.",
    "miss_creature_generic":
        "I couldn't find '{token}'. Try a creature's name, a group like 'all "
        "the cats', 'the elder ones', or '3 hens from the village', or a place "
        "like 'the village' or 'the den'.",
    "miss_room_none_yet":
        "There's no room called '{token}' - there aren't any rooms yet. Dig for "
        "materials and build one first.",
    "miss_room_list":
        "There's no room called '{token}'. Your rooms are: {options}.",
    "miss_look_near_room":
        "I couldn't find '{token}'. Did you mean the room {options}? Say yes, "
        "or name the one you mean.",
    "miss_look":
        "I couldn't find a room, creature, 'village', or 'den' called '{token}'. "
        "{hint}",
    "miss_move_no_room":
        "There's no room called '{token}'. Build one first, or move to 'village'.",
    "expand_which_of_kind":
        "'{token}' is a kind of room, not one of yours. Your {token} rooms are: {rooms}. Say 'expand {first} by 2'.",
    "miss_room_simple":
        "There's no room called '{token}'.",
    "miss_list":
        "I couldn't find a group or room called '{token}' to list. Try 'list "
        "cats', 'list elders', 'list the lonely ones', 'list rooms', or a room "
        "name.",
    "no_command":
        "I didn't catch a command in '{text}'. {hint} Say 'help' for the full "
        "list.",
    "not_understood":
        "I didn't understand '{text}'. {hint} Say 'help' for the full list.",
    "say_move_syntax":
        "To move a creature, say: move <creature> to <room or village>. For "
        "example: move Mittens to Cozy Room.",
    "move_to_where":
        "Move {creature} to which room? Say: move {creature} to {sample}. "
        "You can move to: {places}.",
    "say_rename_syntax":
        "Say: rename <creature or room> to <new name>.",
    "say_convert_syntax":
        "Say: convert <room> to <room type>.",

    # ---- "Edit a critter" walkthrough (text layer) ----
    # Change something about an animal you already made. {critter} is the kind;
    # {thing} is what you're changing; {current} is what it is now; {options} is
    # the list of changeable things.
    "edit_which":
        "What shall we change? An animal, like 'edit chinchilla', a kind of "
        "room, like 'edit the grain bin', or one of the park's settings, like "
        "'change how fast life goes'.",
    "edit_no_critter":
        "I couldn't find a critter called '{token}' to change. Your critters "
        "are: {options}.",
    "edit_menu": "What would you like to change about {critter}? {options}? Say 'done' when you're finished.",
    "edit_ask":
        "For {critters}, {thing}. Right now it's {current}. What would you like "
        "it to be?",
    "edit_unknown_field": "I'm not sure which bit that is.",
    "edit_saved":
        "I changed {thing} for {critters}. Anything else you'd like to change?",
    "edit_done":
        "All done editing {critter}. They're all set.",
    "edit_bad_value":
        "I didn't quite catch that for {thing}. {hint}",

    # ---- how the ebbing attention number is said in a listing ----
    # It is NOT a measure of the keeper. It's how recently this one has been
    # fussed over, it ebbs on purpose, and it's meant to be topped up.
    "fuss_none":
        "due a cuddle",
    "fuss_some":
        "cuddles {pct}%",

    # ---- moving and caring for a group, expanding, and the page foot ----

    "move_group_where":
        "Move them where? Say: move <group> to <room or village>. For example: move everyone in Indoor 1 to village.",
    "move_group_nobody":
        "{label} -- no one to move.",
    "care_group_nobody":
        "{label} -- no one to care for there right now.",
    "care_group_done":
        "Cared for {label}: {how}.",
    "expand_added":
        "Added {n} slot{s} to {room} - it now holds {total}.",
    "species_no_blurb":
        "No write-up for {kinds} yet.",
    "species_no_blurb_but":
        "No write-up for {kinds} yet, but one of them might be described as: {example}.",
    "den_room_nudge":
        "Little ones are waiting at {place} for a room of their own. To keep one, build or expand a room and welcome them in before they grow up and head off into the wild — dig in the park, then build (or 'expand <room>' if you've got space to widen).",
    "page_footer":
        "Page {page} of {pages} -- say {moves}.",
    # ---- auto-breeding, and your own names for rooms ----

    "autobreed_park_on":
        "Auto-breeding is ON for the whole park - bonded pairs will have "
        "babies on their own over time, even between your visits.",
    "autobreed_park_off":
        "Auto-breeding is OFF for the whole park - pairs will only breed when "
        "you say 'breed <room>'.",
    "nicknames_yours": "Your own names for rooms: {names}.",
    "nicknames_none":
        "You haven't given any room a name of your own yet. Say: remember <room> as <your name for it>.",
    "nicknames_none_live": "None of your room names point anywhere just now.",
    "nicknames_dead":
        "These don't point anywhere any more: {names}. Say 'forget <name>' to drop one, or 'remember <room> as <name>' to point it somewhere.",
    "nickname_saved":
        'Got it -- from now on "{nickname}" means {room}, just for you.',
    "nickname_many_rooms":
        "A few rooms match '{ref}' ({rooms}) -- name just one.",
    "nickname_no_such_room":
        "I don't see a room called '{ref}'. Your rooms are: {rooms}.",
    "nickname_no_rooms_yet":
        "There aren't any rooms yet to name.",
    # ---- teaching a word, refusing a name, and the keeper's nudges ----
    # The park negotiating vocabulary with you, in wording you can set --
    # and the carer hints, which are the voice that suggests what a kin
    # does next in your park.

    "teach_verb_done":
        "Got it -- '{word}' now counts as '{means}'.",
    "teach_species_done":
        "Got it -- '{word}' now means the {kind}.",
    "teach_unknown_meaning":
        "I don't know '{means}' myself, so I can't point '{word}' at it. Use a verb, an animal, or one of the park's dials -- say 'settings' to hear those.",
    "name_is_a_species":
        "'{name}' is a kind of animal, so it would confuse commands like 'care for all the {word}s'. Pick something else.",
    "name_is_a_room_type":
        "'{name}' is a kind of room, so it would confuse 'build' and 'convert'. Pick something else.",
    "name_is_a_group_word":
        "'{name}' is a word commands use to mean a group, so it would confuse things like 'care for {word}'. Pick something else.",
    "carer_hint_breed":
        "{one} and {other} are grown and bonded, and there's room to raise young in {room}",
    "carer_hint_welcome":
        "{room} has space for company -- someone new could be welcomed",
    "carer_hint_expand":
        "{room} is full -- expanding it makes room for more",
    "carer_hint_care":
        "{room}'s {meter} is running low",
    # ---- what a place IS, and the creature card ----
    # The village and the den describing themselves when empty are the
    # sanctuary's own words about what it is for -- the most
    # meaning-carrying lines in the park, and the last ones still ours.

    "village_empty":
        "{place} is quiet right now — no one's settled here yet. It's a home for those who can't return to the wild, or who'd simply rather stay.",
    "village_title":
        "{place} - a safe home for those who live here (no one needs moving; they're settled)",
    "den_empty":
        "{place} is empty just now — it's the overflow nursery. When a litter is born with no room to spare, the little ones wait here until you make space to keep them.",
    "den_title":
        "{place} - little ones waiting for a room of their own",
    "care_species_none":
        "You don't have any {kinds} to care for right now.",
    "care_species_done":
        "Gave every {kind} some love: {how}.",
    "creature_card_lives_in":
        "Lives in: {place}.",
    "move_already_in_village":
        "{name} is already in {place}.",
    "species_lives_in":
        "They live in: {places}.",
    # ---- changing a critter, and the words you taught ----
    # The hint when an answer to 'edit <critter> <thing>' doesn't parse,
    # and everything 'taught' / 'forget' say back.

    "edit_hint_care_word":
        "Something short that you'd type to do it, like 'feed', 'greet' or 'sit with'.",
    "edit_hint_litter_word":
        "Try a word like 'litter', 'clutch', or 'brood'.",
    "edit_hint_pace":
        "Say 'fast', 'normal', or 'slow'.",
    "edit_hint_name_style":
        "Say 'whole names' or 'blended names'.",
    "edit_hint_litter_size":
        "Try a number like '3', or a range like '1 to 4'.",
    "edit_hint_chance":
        "Try a percent like '10', or a chance like '0.1' (0 = never).",
    "edit_hint_sex_words":
        "Give two words -- female first, like 'hen, rooster'.",
    "edit_hint_name":
        "Give them a name, like 'chinchilla'.",
    "edit_hint_unknown_field":
        "I'm not sure how to change that.",
    "edit_hint_description":
        "Tell me what they are, in as many words as you like -- the shape of them, how they move.",
    "edit_hint_litter_bonus":
        "Try a number -- '0' turns it off, or '6' means up to 6 extra babies.",
    "edit_hint_meter_draw":
        "Try a number. 1 is an ordinary appetite, 0.5 is half as much, 3 is three times as much.",
    "forget_done":
        "Okay -- I've forgotten '{word}'. It's just words again now, not a move. (Teach it again any time with: teach {word} = <a verb or animal I know>.)",
    "forget_builtin":
        "'{word}' is a word I'm built to know, not one you taught -- so there's nothing to forget. If it's doing the wrong thing, point it where you want with: teach {word} = <the verb you mean>.",
    "forget_not_taught":
        "I don't have '{word}' as a taught word, so there's nothing to forget.",
    "taught_row_action":
        "{word} -> {means} (an action)",
    "taught_row_creature":
        "{word} -> {means} (a creature)",
    "taught_batch_hint":
        "For a whole batch at once, hand-edit your word-list file (say 'vocab' for its location).",
    "taught_none":
        "You haven't taught me any new words here yet -- I'm running on my built-in vocabulary.",
    "taught_list":
        "Words you've taught me here:\n{rows}\n\nSay 'forget <word>' to remove one, or teach it again to change what it points at.",
    # ---- the names of your own word files ----
    # Shown by 'words', which is the door to every other editable file
    # in the park -- and the labels ON that door were the one part of it
    # written in ink. The keeper: the funniest place to still be holding
    # the pen.

    "wordfile_actions":
        "Actions — what a kin does (pet, feed…)",
    "wordfile_everyone":
        "Everyone — words that care for all",
    "wordfile_newcomers":
        "Newcomers — 'someone new' words (adopt asks which)",
    "wordfile_everywhere":
        "Everywhere — words meaning 'in every room'",
    "wordfile_living":
        "Let live — words that welcome a species to a room",
    "wordfile_what_each_does":
        "What each does — the note under every line of help",
    "wordfile_grouping":
        "Grouping — 'all' words and words to skip",
    "wordfile_politeness":
        "Politeness — padding peeled off a command",
    "wordfile_session":
        "Walkthrough — your skip / cancel / done words",
    "wordfile_questions":
        "Questions — your own ways of asking",
    "wordfile_groups":
        "Groups — your names for kinds (the oldies…)",
    "wordfile_rooms":
        "Rooms — nicknames for your rooms (the cottage…)",
    "wordfile_room_types":
        "Room types — names for KINDS of room (hutch…)",
    "wordfile_meters":
        "Meters — names for care meters (grub = food)",
    "wordfile_create":
        "Create — what 'make a ___' makes (pond = room)",
    "wordfile_answers":
        "Answers — your yes / no words (mhm = yes)",
    "wordfile_spellings":
        "Spellings — mend little slips (fro = for)",
    "wordfile_views":
        "Views — words for the game's own views (the fallen = memorial)",
    "wordfile_phrasings":
        "Phrasings — natural phrasings (find = look, where is = look)",
    "wordfile_creature_nicknames":
        "{kind} — nicknames",
    # ---- making and editing a thing: the walkthrough's own words ----
    # The hints when an answer doesn't parse, the collision refusals, the
    # recap and the step-back. This is where a kin and a non-coder both
    # spend their time, and it answered in wording nobody could change.

    "walkthrough_recap":
        "Here's what we have so far:\n{answers}\n(Say 'back' to redo the last one, or 'cancel' to leave it for later.)",
    "walkthrough_step_back":
        "Alright, one step back -- forget what you said there.",
    "make_room_need_name":
        "I do need a name for the room. What should this kind of room be called? (Or say 'cancel'.)",
    "make_room_bad_name":
        "I couldn't make a name out of that -- try letters, like 'grotto' or 'sky nest'.",
    "make_room_name_taken":
        "There's already a room called '{name}'. Pick a different name.",
    "make_room_failed":
        "Hmm, I couldn't finish making it: {why} You can try again.",
    "make_animal_need_name":
        "I do need a name to get started. What should this animal be called? (Or say 'cancel'.)",
    "make_animal_bad_name":
        "I couldn't make a name out of that -- try letters, like 'owl' or 'sea dragon'.",
    "make_animal_name_taken":
        "There's already a {name} in the game. Pick a different name.",
    "make_animal_failed":
        "Hmm, I couldn't finish making it: {why} You can try again.",
    "make_animal_restart":
        "Starting a new animal from the top. The one you were making is kept: say 'unfinished' to see it.",
    "make_animal_restart_hint":
        "Starting a new animal from the top. The one you were making is kept: say 'unfinished' to see it. (Say 'cancel' if you'd rather stop altogether.)",
    "make_animal_done":
        "Done -- {kinds} live in your park now! Want to give them a room of their own, so they're not sharing with other animals? (yes / no) — or just 'adopt {kind}' if a room already suits them.",
    # ---- the catalogs: what the park HAS, listed ----
    # The pattern here was consistent and backwards: in every one of
    # these the EMPTY state had a key and the content did not, so the
    # park could tell you in your own words that it had nothing to
    # say, and only in ours when it had something.

    "meters_overview_title":
        "Care meters:",
    "meters_overview_row":
        "- {room}: {meters}.",
    "meters_low_note":
        "Could use a top-up: {list}. (Say 'refill all' to fill every meter.)",
    "meters_all_topped_up":
        "Everything's topped up — nobody's going hungry.",
    "one_meter_title":
        "{meter}, room by room:",
    "one_meter_row":
        "- {room}: {level}",
    "one_meter_fill_hint":
        "Top it up everywhere with 'fill {word} everywhere'.",
    "species_catalog_title":
        "Animals in your park:",
    "species_catalog_row":
        "- {kind} — {n}, in {places}",
    "species_catalog_none":
        "No animals in your park yet.",
    "species_catalog_and_more":
        ", and {n} more",
    "species_catalog_others":
        "Others you could welcome, if you'd like: {names}. (Build them a home, then 'adopt <name>'.)",
    "adoptable_with_letter":
        "Animals starting with {letter}: {names}. Welcome one with 'adopt "
        "{first}'.",
    "adoptable_none_with_letter":
        "No animals start with '{letter}' yet. Say 'animals' to hear them all.",
    "adoptable_already_keep":
        "You already keep: {names}.",
    "adoptable_title":
        "{n} animals you can welcome — say 'adopt <name>', or 'animals c' for just one letter:",
    "adoptable_row":
        "{letter}: {names}",
    "room_types_title":
        "Kinds of room you can build:",
    "room_types_row":
        "- {name} — for {who} — needs {cost}",
    "room_types_no_animals":
        "no animals yet",
    "catalog_and_more_kinds":
        "...and {n} more kinds.",
    "meter_kinds_title":
        "Care meters, by kind of room:",
    "meter_kinds_row":
        "- {name} rooms: {labels}",
    "settings_row":
        "- {dial}: {value}.",
    # ---- naming a group back to you, and the gifts line ----
    "group_label_all":
        "all the {what}",
    "group_label_in":
        "{label} in {where}",
    "gift_from":
        "{thing} from {giver}",
    "gifts_and_more":
        "and {n} more",

    # ---- who is here with them ----
    "company_group":
        "{who} {names}",
    "company_just_a_count":
        "{n} {who}",

    # ---- the memorial rows, and breeding more than one room at once ----
    "memorial_row":
        "- {name} the {kind}{note}",
    "memorial_note":
        " — {note}",
    "memorial_gift_from":
        "who {giver} gave the {thing} to",
    "memorial_gift_given":
        "who was given the {thing}",
    "breed_nowhere_for_group":
        "There's nowhere to breed for {label} - breeding happens in rooms, "
        "not the village or the den.",

    # ---- the send-off, the newborn, and who is expecting ----
    # The emotional beats. Every one of these was a plain sentence in code:
    # the words a park says when someone grows up and leaves, when someone is
    # born, and when a pair is expecting. The ones for a creature who has left
    # for the wild reuse wild_emigration_one / _many, which were stranded by
    # the desktop window's retirement and are for exactly this.
    "departure_grown_one":
        "{names} has grown up and set off into the wild to live.",
    "departure_grown_many":
        "{n} little ones have grown up and headed into the wild: {names}.",
    "departure_and_others":
        ", and {n} others",
    "departure_see_memorial":
        " (You can see everyone who's left with 'look memorial'.)",
    "meet_line":
        "{name} - {a} {who}",
    "meet_line_with_personality":
        "{line}, {personality}",
    "expecting_title":
        "Expecting babies soon:",
    "expecting_row":
        "- {a} {kind} pair{where}{count}{when}",
    # The row when both parents are still findable, which is nearly always.
    # A separate message rather than a slot bolted onto the line above, so a
    # park that has already reworded that one keeps its words for the case
    # where a parent has moved on or died.
    "expecting_row_named":
        "- {who} ({kind}){where}{count}{when}",
    "expecting_where":
        " in {room}",
    "expecting_how_many":
        " ({n} on the way)",
    "expecting_how_many_plain":
        ", {n} on the way",
    # The one thing the list never said, and the thing you actually open it to
    # find out. `due_at` has been on every record the whole time; nothing
    # printed it. A fragment like the two above rather than a sentence of its
    # own, so it can be reworded or blanked on its own -- and so the row stays
    # ONE line however much it carries. The full-sentence version of this
    # ("...arrives in 40 minutes", one per pair) is the shape that flooded a
    # screen reader over a big park and was retired for it; this is the same
    # information asked for rather than pushed.
    "expecting_when":
        ", arriving in {when}",

    # ---- the help text, in four blocks under the verb table ----
    # Each is separate so you can reword one without holding the others in
    # your head, and so blanking one turns that section off.
    # ---- help: a menu, and a page for each thing on it (tff_help.py) ----
    # On a page, "  what you type: what happens". The part before the colon is
    # typed for real by dev/help_complete_smoke.py.
    "help_menu_intro":
        "Type what you'd like to do, one thing at a time. For more about any of "
        "these, say help and its name:",
    "help_menu_row": "  help {page}: {about}",
    "help_menu_end":
        "Say help and any word, like help adopt, to hear about just that. Say "
        "help everything to hear it all, a bit at a time. Something wrong? Say report.",
    "help_more": "Say next for more.",
    "help_no_more": "That's all of the help.",
    "help_other_words": "You can also say: {words}.",
    "help_see_page": "There's more under help {page}.",
    "help_about_start": "new here? Start with this.",
    "help_page_start":
        "How to start\n"
        "You look after a park of small animals. You dig for bits and pieces, build rooms from them, and welcome animals in, two at a time. They grow up, make friends, pair off and have babies. You can't lose, and you can't be late.\n"
        "  dig 50: gather things to build with. Dig as often as you like.\n"
        "  what can i build: the kinds of room, and what each one needs.\n"
        "  build indoor: make a room, once you have enough.\n"
        "  what can i adopt: the animals you can welcome.\n"
        "  adopt {animal}: welcome a pair of them into a room that suits them.\n"
        "  go to {room}: step inside.\n"
        "  look: see who's there and how they are.\n"
        "  care: look after everyone where you're standing.\n"
        "Type one thing at a time, in your own words. If I don't follow, I'll ask.",
    "help_about_looking": "look, go, leave, rooms, areas, list, who, memorial.",
    "help_page_looking":
        "Looking around and getting about\n"
        "  look: where you're standing. Out in the park, that's all your rooms.\n"
        "  look at {creature}: one animal, and who they're with.\n"
        "  tell me about {animal}: every one of that kind, and where they are.\n"
        "  look at {room}: a room, without going there.\n"
        "  look at the park: everything, wherever you are.\n"
        "  rooms: every room you have.\n"
        "  go to {room}: step inside. Just its name works too.\n"
        "  go to the village: visit the ones who live there.\n"
        "  go to the den: visit babies who had no room to be born in.\n"
        "  leave: step back out to the park.\n"
        "  where am i: where you're standing.\n"
        "  where can i go: the places near you.\n"
        "  areas: the parts of the park you've put rooms in.\n"
        "  list {animal}: everyone of one kind.\n"
        "  list everyone in {room}: who lives in a room.\n"
        "  who: who's with whom, and who's on their own.\n"
        "  needs: what's running low where you are, and what to type for it.\n"
        "  meters: the supplies each kind of room uses.\n"
        "  memorial: everyone who grew up and left for the wild. Add a name to find them.\n"
        "  expecting: pairs with babies on the way.\n"
        "When a list is long, say next, previous, or all.",
    "help_about_caring": "care, pet, refill, needs, train, adopt, move, rename.",
    "help_page_caring":
        "Looking after your animals\n"
        "You reach whoever is where you are, so step into a room first.\n"
        "  care: fill up the room, give everyone some love, and do a little for each need.\n"
        "  pet {creature}: just the one. They'll know you better for it.\n"
        "  pet: everyone in the room. You can also say sit by, sit with, cuddle, or any animal's own word for a fuss. They work for everybody.\n"
        "  refill: just the room's food, water and so on.\n"
        "  refill water everywhere: one supply, in every room.\n"
        "  needs {animal}: everything that kind of animal needs, and what to type for each.\n"
        "  needs {creature}: the same for one animal, and how each is doing.\n"
        "  {meet} {creature}: looks after one need, their {need}. Leave the name off to do it for everyone there. Each kind of animal has its own words for this, and needs tells you them.\n"
        "  train {creature}: help one learn what their kind can learn, like coming when called. Leave the name off for everyone there.\n"
        "  adopt {animal} into {room}: welcome a new pair. Say how many, or boys or girls, like adopt 3 male {animal}s.\n"
        "  species c: the kinds you can welcome that start with c. Leave the letter off for all of them.\n"
        "  move {creature} to the village: a settled home. Name a room instead to move them there.\n"
        "  rename {creature} to Biscuit: a new name.\n"
        "  tidy names: if two share a name, give each their own.\n"
        "  give stick to {creature}: a present, theirs to keep.\n"
        "  purr: or smile, wave, dance, sing and more. It changes nothing. It's just nice.\n"
        "You can name a group anywhere you'd name one animal: all the {animal}s, the babies, the elders, the girls, the lonely ones, the bonded pairs, everyone in {room}. You can put them together, like all the lonely elder {animal}s. Colours work too, like the grey {animal}s, and so does family, like {creature}'s babies, sisters, mate or friends.",
    "help_about_families": "breed, autobreed, expecting.",
    "help_page_families":
        "Families and babies\n"
        "  who: who's with whom where you are.\n"
        "  breed {room}: ask the pairs in there to try for babies.\n"
        "  expecting: who has babies on the way.\n"
        "  autobreed: hear whether pairs may have babies without being asked.\n"
        "  autobreed on: let them. Say off to stop.\n"
        "  autobreed {room} off: just one room.\n"
        "  autobreed {room} park: put that room back with the rest. In the room, just say autobreed park.\n"
        "Animals who share a room make friends. Two who suit each other become a pair, and pairs are for life. A pair can have babies when both are grown and rested, and the room is looked after. Babies need a free space. With none, they wait in the den.",
    "help_about_rooms": "build, expand, shrink, convert, remove, accepts, let.",
    "help_page_rooms":
        "Rooms\n"
        "  what can i build: every kind, and what it needs.\n"
        "  build indoor: make one. You do this out in the park.\n"
        "  accepts {room}: which animals can live there, and how much space is left.\n"
        "  let mice live in {room}: welcome another kind of animal to a room.\n"
        "  expand {room} by 2: make more space.\n"
        "  shrink {room} by 1: make less, and get bits back.\n"
        "  rename {room} to the burrow: a new name, for everybody.\n"
        "  remember {room} as my spot: your own name for it. Only you see it.\n"
        "  put {room} in the upstairs: group rooms into areas. Naming an area makes it.\n"
        "  convert {room} to outdoor: turn it into another kind of room. Anyone it doesn't suit moves out.\n"
        "  remove {room}: take an empty room apart and get everything back. It asks you first.\n"
        "  make a new room: invent a whole new kind.",
    "help_about_things": "dig, things, give, keep, take.",
    "help_page_things":
        "Things you find\n"
        "  dig 50: look for more. Most of it is for building. Some of it is treasure.\n"
        "  things: what you have.\n"
        "  give stick to {creature}: a present. You can give anything you have.\n"
        "  keep stick in {room}: put something in a room, for everyone to see.\n"
        "  take stick from {room}: pick it up again.\n"
        "  expand {room} with treasure: use a treasure you found to make a room bigger.\n"
        "Old animals living in a room make things for you too, now and then.",
    "help_about_making": "make, edit, unfinished, carry on, discard.",
    "help_page_making":
        "Making your own animals and rooms\n"
        "  make a new critter: invent an animal. I'll ask you about it, one thing at a time.\n"
        "  invent an owl: the same, with the name already given.\n"
        "  make a new kind of {animal}: start from one you have, and change what's different.\n"
        "  make a new room: invent a kind of room.\n"
        "  edit {animal}: change an animal you already have. You only touch the part you name.\n"
        "  edit {animal} colours: straight to one part. Then say add amber, remove grey, or change grey to silver.\n"
        "  edit {animal} what they need: hear its needs, and pick one to change.\n"
        "  edit {animal} stages: the stages of its life. Add as many as you like, rename them, or take one away.\n"
        "  edit room type indoor: change a kind of room.\n"
        "  unfinished: the ones somebody started and hasn't finished.\n"
        "  carry on: go on with one. If there are a few, say which, like carry on with owl.\n"
        "  discard owl: throw one away. It can't be brought back.\n"
        "While I'm asking, you can say: you pick, to let me choose. Back, to redo the last one. Review, to hear it so far. Cancel, to leave it for later. Everything you've answered is kept, and anyone here can carry it on. Each thing you do for an animal needs a word of its own. If one's taken, I'll say what it does, and ask for another.",
    "help_about_words": "teach, taught, forget, remember, words, reload.",
    "help_page_words":
        "Teaching me your words\n"
        "  teach fuss = pet: now fuss means pet.\n"
        "  taught: the words you've taught me.\n"
        "  forget fuss: take one back.\n"
        "  remember {room} as my spot: your own name for a room. This one is only for rooms.\n"
        "  words: where your word files are, if you'd like to change them yourself.\n"
        "  check my rules: I read your files back, and say if anything's wrong.\n"
        "  reload: read your files again, after you've changed them.\n"
        "You can teach me a word for anything I do, for an animal, or for a setting. If I don't know a word, I'll offer to learn it. A word that already does something can't be taught as something else, and I'll tell you what it does.",
    "help_about_people": "who can come in, passwords, what each of them can do.",
    "help_page_people":
        "Who can come into your park\n"
        "  who can come in: everybody on the list, and what each of them can do.\n"
        "  let Quill in: I'll make a password for them, and say it to you once.\n"
        "  new password for Quill: if it's lost. The old one stops working.\n"
        "  new password for me: so you can get in as the owner from somewhere else.\n"
        "  Quill can't come in: stop just that one.\n"
        "  Quill can't change animals: that's editing kinds of animal and kinds of room. People can, until you say they can't.\n"
        "  Quill can remove rooms: only you can, until you say so.\n"
        "  Quill can change settings: that's also pausing time, babies for the whole park at once, and forgetting or changing words you've taught me. Only you can, until you say so.\n"
        "  Quill can replace the park: that's reset, and bring back. Only you can, until you say so.\n"
        "  turn the shared password off: the one everybody used before. Do this once they all have their own.\n"
        "Only the owner can say these. When you open the park to host it, that's you, and there's nothing to type. To take any of them back, say the same thing with can or can't.",
    "help_about_park": "settings, change, pause, resume, mute, backups, report, reset.",
    "help_page_park":
        "Running the park\n"
        "  settings: how fast life goes, how often babies come, and more. Say settings all for every one.\n"
        "  change how fast life goes: change one. Use the name you heard in settings.\n"
        "  pause: stop time. Nobody ages and nothing runs out.\n"
        "  resume: start it again. The time you missed doesn't catch up.\n"
        "  mute sounds: quiet the sounds. You can also mute ambient, for the little moments, or others, for what other people do.\n"
        "  unmute sounds: bring them back.\n"
        "  rename the village to the hollow: the den can have a new name too.\n"
        "  backups: copies of your park.\n"
        "  bring back: put a copy back. I'll ask which. The park you have now is kept first.\n"
        "  reset: start over from nothing. I'll check you mean it, and keep a copy.\n"
        "  report: something wrong or odd? Say report and what happened. You hear all of it before anything is sent.\n"
        "  help: this.\n"
        "The park saves itself. If you share it, everyone plays in the same one, and you'll hear what the others do.",
    "help_about_world": "growing up, the village, the den, the wild.",
    "help_page_world":
        "How the park works\n"
        "Time is real. The park keeps going while you're away, and tells you what you missed.\n"
        "Growing up: animals start as babies, grow up, and get old. How long that takes depends on the kind.\n"
        "The wild: some old ones set off to live out there. You can always find them with memorial.\n"
        "The village: a settled home. Nobody there gets hungry or lonely, so they don't need looking after. Animals with a disability never leave for the wild. They come to live here when they're old.\n"
        "The den: where babies wait if there was no space for them. When they grow up they leave for the wild, unless you move them into a room first.\n"
        "Supplies: food, water and the rest run down slowly. If a room gets low, its pairs wait to have babies. Nobody gets ill, and nobody dies of it.\n"
        "Needs: food and water belong to the room. Needs belong to each animal, like a cat's time in the sun. Most run down slowly, and care does a little for all of them at once. A few are taught, like coming when called. Care doesn't do those. Do one a few times and they've learned it for good.\n"
        "Lonely: this means nobody they know is with them. It doesn't mean you've been away too long.\n"
        "You and them: each animal gets to know you when you pet them or give them something. That never fades.\n"
        "Areas, kinds of animal, kinds of room, and every word I say can be yours.",

    # ---- the two most-read blocks in the game ----
    # Every word inside these came from a file already; the frame holding them
    # together was English in Python, which meant the lines you read most were
    # the ones you couldn't touch. {a} is worked out from the word that follows
    # it, so 'a'/'an' comes out right whatever you call a mood or a room type.
    "creature_line":
        "{name} - {a} {mood} {stage} {sex} {kind} ({age}), {fuss}{tag}",
    "creature_age_old":
        "{age} old",
    "breed_tag_soon":
        ", can breed in {when}",
    "breed_tag_too_old":
        ", too old to breed",
    "room_heading":
        "{name} ({a} {kind} room) - {filled} of {slots} slots filled:",
    "room_empty":
        "(empty)",
    "room_care":
        "Care: {meters}.",

    # ---- 'words' -- where your own words live ----
    "words_where":
        "Your words live in plain text files here:\n  {folder}\n"
        "Edit any of them and it works on your very next line -- no restart."
        "\n\nThe most useful one is actions.txt -- your word for a thing the "
        "game does ('fuss = pet').\n\nOr don't edit anything: type your word at me, and when "
        "I don't know it I'll ask what it means and remember your answer."
        "\n\nSay 'words all' for the full list of {n} files.",
    "words_all_head":
        "Every word file you own, in {folder}:",

    # ---- 'here' used while standing out in the park ----
    "here_but_nowhere":
        "You're out in the park, so 'here' isn't anywhere yet. Step into a "
        "room first -- 'go to <room>' -- and then 'here' means that room. Say "
        "'rooms' to hear them.",

    # ---- petting the ones who live in the village ----
    "care_village_no_meters":
        "{place} has no care meters -- nothing there runs down. Try 'pet' to "
        "give them some fuss.",
    "care_village_empty":
        "{place} is empty just now -- no one there to pet.",
    "care_village_done":
        "In {place}: {reactions}.{beloved}",

    # ---- somebody typed a compass word; the park has no compass ----
    "direction_from_park":
        "There's no compass here — the park is places with names. From out "
        "here you can go to: {places}. Say 'rooms' to hear them all.",
    "direction_from_room":
        "There's no compass here — the park is places with names. You're in "
        "{here}. Say 'leave' to step back out, or 'go to' one of: {places}.",
    "direction_nowhere":
        "There's nowhere to go yet — the park is still empty. Try 'dig 50' "
        "out here, then 'build' somewhere.",

    # ---- the same question, once park_words/areas.txt has a shape in it ----
    # One key per LINE, joined by the caller. Not one key holding newlines:
    # this file is 'key: template' one line each, so an embedded newline
    # orphans the rest of the message and the orphan is silently skipped on
    # read. Splitting also means each line can be reworded on its own.
    "direction_area_here":
        "You're in {here}, in {area}.",
    "direction_area_here_unplaced":
        "You're in {here}, which isn't in any area yet.",
    "direction_area_nearby":
        "Nearby: {nearby}.",
    "direction_area_others":
        "Other areas: {others}.",
    "direction_area_all":
        "Areas in the park: {areas}.",
    "direction_area_park":
        "The park is in areas: {areas}.",
    "direction_area_howto_room":
        "Say 'leave' to step back out, 'go to' any room by name, or 'rooms' "
        "to hear them all.",
    "direction_area_howto_park":
        "Say 'go to' any room or area by name, or 'rooms' to hear them all.",

    # ---- putting a room in an area from inside the game ----
    "area_cannot_be_made_alone":
        "Areas aren't made on their own -- one exists the moment a room is in "
        "it. Put a room there and it's yours: try '{example} is in {area}'.",
    # Deliberately does NOT open with {label}. The label carries the place the
    # player named ("everyone in the village"), so the old line came out as
    # "Everyone in the village aren't here -- they're in the village. Go to one
    # of those" -- disagreeing with itself, repeating the place back, and
    # offering a choice of one. {label} is still passed for anyone who wants it.
    "care_affection_elsewhere":
        "They're not here with you. You'll find them in {rooms}. Go there, "
        "then a plain 'pet' reaches everyone.",
    "care_affection_narrowed":
        "The others are in {rooms} -- go there to reach them.",
    "shrink_which_room":
        "Shrink which room? Say 'shrink <room> to <number>', like "
        "'shrink the fish tank to 100'.",
    "shrink_not_smaller":
        "{room} already holds {count}. Say a smaller number to make it cosier.",
    "shrink_occupied":
        "{room} has {living} living in it, so it can't go below that. Move "
        "some of them somewhere else first.",
    "shrink_done": "{room} is down to {count} spaces.{refund}",
    "shrink_done_snug":
        "{room} is down to {count} - just enough for everyone living there."
        "{refund}",
    "shrink_refund": " You get back: {names}.",
    "remove_which_room": "Remove which room? Say 'remove <room>'.",
    "remove_occupied":
        "{room} has {living} living in it, so it can't be removed. Move "
        "them somewhere else first.",
    "remove_done": "{room} is gone. You get back: {names}.",
    "creature_card_colours": "{colours}.",
    "creature_card_disability": "Born with: {what}.",
    "meet_line_disability": ", born with {what}",
    "family_none": "{name} has no {what} in the park.",
    "list_none": "You don't have any {what} right now.",
    "group_label_family": "{name}'s {what}",
    "remove_sure":
        "Remove {room} for good? It's empty, and you'd get back what it's made "
        "of. Say yes, or no.",
    # A room with more ready pairs than one turn can settle. NOT a cap and not
    # a refusal: every one of those litters is still coming, delivered by the
    # world a batch at a time so the park stays answerable meanwhile.
    #
    # Says "waiting their turn", not "nesting". The keeper: the first wording "leaves
    # the impression that they're not ready to try" -- which is the opposite of
    # true, they are ready and queued. It also can't say they've CAUGHT, because
    # each still rolls its chance when its turn comes. A queue is the honest
    # picture and the reassuring one.
    "breed_room_nesting":
        "{count} more pairs in {room} are waiting their turn - their litters "
        "will come through over the next little while.",
    "area_set_done":
        "{room} is in {area} now.",
    "area_set_moved":
        "Moved {room} out of {old} and into {area}.",
    "area_set_already":
        "{room} was already in {area}.",
    "area_set_no_area":
        "Which area? Try something like 'the owl roost is in the aviaries'.",
    "area_set_not_in_a_room":
        "You're out in the park, so there's no 'this room' to place. Name the "
        "room, or step into it first.",
    "area_set_no_such_room":
        "I don't see a room called '{ref}'. Your rooms are: {rooms}.",
    "area_set_failed":
        "I couldn't write to your areas file just now, so {room} is still "
        "where it was. Nothing was lost.",

    # ---- asking which way auto-breeding is set ----
    "autobreed_status_on":
        "Auto-breeding is ON — pairs will have babies on their own over time, "
        "even while you're away. Say 'autobreed off' to stop that.",
    "autobreed_status_off":
        "Auto-breeding is OFF — nobody will have babies unless you say "
        "'breed <room>'. Say 'autobreed on' if you'd like them to.",

    # ---- a single room holding its own answer ----
    # One switch is the wrong grain: mice fill a room faster than you can build
    # slots for them while something slower sits at two pairs for days.
    "autobreed_room_on":
        "Auto-breeding is ON in {room} — its pairs will have babies on their "
        "own, whatever the rest of the park is doing. Say 'autobreed {room} "
        "park' to put it back with the rest.",
    "autobreed_room_off":
        "Auto-breeding is OFF in {room} — nothing there will breed unless you "
        "say 'breed {room}'. The rest of the park is unaffected. Say "
        "'autobreed {room} park' to put it back with the rest.",
    "autobreed_room_follow":
        "{room} follows the park again — auto-breeding is {word} there.",
    "autobreed_room_status_own_on":
        "{room} has its own answer: auto-breeding is {word} there. Say "
        "'autobreed {room} park' to put it back with the rest.",
    "autobreed_room_status_own_off":
        "{room} has its own answer: auto-breeding is {word} there. Say "
        "'autobreed {room} park' to put it back with the rest.",
    "autobreed_room_status_inherited_on":
        "{room} follows the park, so auto-breeding is {word} there. Say "
        "'autobreed off in {room}' to give it its own answer.",
    "autobreed_room_status_inherited_off":
        "{room} follows the park, so auto-breeding is {word} there. Say "
        "'autobreed on in {room}' to give it its own answer.",
    "autobreed_exceptions":
        "Rooms with their own answer — {parts}. To put one back with the rest, "
        "say 'autobreed {room} park'.",
    "move_left_behind":
        "Left without their mate: {names}, in {rooms}. If they're young enough "
        "they can find someone new. To keep them together, say 'move {first} "
        "to the village' too.",
    "autobreed_rooms_on": "breeding on their own: {rooms}",
    "autobreed_rooms_off": "held still: {rooms}",
    "autobreed_no_such_room":
        "There's no room called '{name}'. Say 'autobreed on' or 'autobreed "
        "off' for the whole park, or name a room: {rooms}.",

    # ---- a crowded room, in a couple of lines instead of a roll call ----
    "room_glance_who":
        "{who} live here.",
    "room_glance_all_well":
        "Everyone here is content.",
    "room_glance_needs":
        "{n} could use some attention — {name} most of all.",
    "room_glance_needs_one":
        "{name} could use some attention.",
    "room_glance_needs_many":
        "A bit of fuss wouldn't go amiss in here — {name} most of all.",
    "room_glance_more":
        "Say 'list {room}' to meet them a page at a time.",

    # ---- tidy names: giving everyone their own name back ----
    "tidy_names_none":
        "Everyone already answers to their own name — nothing to tidy.",
    "tidy_names_done":
        "Tidied {n} {word}. Everyone answers to their own name again.",
    "tidy_names_done_partial":
        "Tidied {n} {word} — as far as their names files reached.",
    "tidy_names_left":
        "{n} are still sharing a name — their species has run out of spare "
        "names to give.",
    "tidy_names_exhausted":
        "I couldn't find spare names for the {n} still sharing one — their "
        "species has run out. Adding more names to their names file would give "
        "me something to hand out.",
    "tidy_names_shadow_more":
        "...and {n} more who were wearing a room's name.",
    "tidy_names_group":
        "{count} were called {name} — one kept it, the rest have their own now.",
    "tidy_names_more":
        "...and {n} more names that were being shared.",
    "tidy_names_shadow":
        "{old} shared a name with the room {room}, so commands couldn't tell "
        "them apart — they're {new} now.",

    # ---- lines that were reaching players from code only ----
    # These all went through _say, so they LOOKED editable, but the key
    # was never registered here -- so they never appeared in
    # announcements.txt and fell back to the code default forever. The
    # wording below is byte-identical to that default: nothing anyone
    # reads changes, it just becomes theirs to reword.
    "adopt_what":
        "Adopt which animal? There are {n} kinds — name one like 'adopt cat', "
        "or say 'animals' to hear them all (or 'animals c' for just the ones "
        "starting with C).",
    "breed_none_yet":
        "There are no rooms to breed in yet -- dig for materials and build a "
        "home first.",
    "breed_which":
        "Breed which room? Your rooms are: {options}. Try 'breed {first}', or "
        "'breed all' to try every room at once.",
    "build_which":
        "Build which kind of room? You can build: {options}. Try 'build "
        "indoor'.",
    "edit_all_is_type":
        "Changing every {kind} room at once means editing the {kind} TYPE -- "
        "the template they're all built from, and every new one after. Say "
        "'edit type {kind}' for that. To change just one, name it: {rooms}.",
    "edit_no_room":
        "I couldn't find a room called '{token}' to change. Your rooms are: "
        "{options}.",
    # Names all THREE kinds of thing 'change' can act on. It used to name only
    # critters and rooms, so someone following the settings list -- which ends
    # by saying "change <the one you mean>" -- got told their park dial wasn't
    # a critter, which is true and no help at all.
    "edit_no_target":
        "I couldn't find a critter, a room or a park setting called '{token}'. "
        "Your critters: {crit}. Your rooms: {rooms}. Say 'settings' to hear "
        "the park's dials.",
    "edit_room_or_type":
        "'{token}' is your room. Renaming just that one: 'rename {token} to "
        "<new name>' -- or 'remember {token} as <name>' for a name only you "
        "use. If you meant the {kind} room TYPE (the template -- it changes "
        "every {kind} room you build from now on), say 'edit type {kind}'.",
    "edit_type_confirm":
        "There's no room called '{token}' in your park. There IS a {kind} room "
        "TYPE -- the template every {kind} room is built from, so changing it "
        "affects every one you build from now on. If that's what you meant, "
        "say 'edit type {kind}'. Your rooms right now: {rooms}.",
    "edit_which_kind":
        "Did you mean the {name} room, or the {name} critter? Just say 'room' "
        "or 'critter'.",
    "expand_no_slots":
        "{place} doesn't have slots to add -- it's home to everyone who's "
        "settled there, and it never runs out of room. Rooms are the ones you "
        "expand.",
    "expand_none_yet":
        "There are no rooms to expand yet -- dig for materials and build a "
        "home first.",
    "expand_which":
        "Expand which room? Your rooms are: {options}. Try 'expand {first}' "
        "(or 'expand {first} by 2' to add several slots).",
    "nothing_to_finish":
        "Okay -- never mind. Nothing was in progress. Say 'look' to see the "
        "park, or 'help' for what I know.",
    "room_edit_ask":
        "Okay -- the {room}'s {thing}. What should it be now? (right now: "
        "{current})",
    "room_edit_bad":
        "I didn't quite catch that for {thing}. {hint}",
    "room_edit_done":
        "All done with the {room} room. Set.",
    "room_edit_menu":
        "Editing the {room} template. You can change its: {options}. Say one "
        "-- like 'name' -- or 'done'.",
    "room_edit_saved": "I changed the {room}'s {thing}. Anything else you'd like to change?",
    # Said when a guest-list edit LEAVES an animal on the list because this
    # room type is the only home it has. remove_room_type_from_species refuses
    # to strand a species and hands back False "so the caller can say so" --
    # and for a long time no caller did, so the edit answered "Lovely --
    # changed" and quietly kept them.
    "room_edit_species_kept":
        "{names} stayed on the list - the {room} is the only home they have.",
    "room_edit_unknown":
        "I can change the room's: {options}. Which one? (Or say 'done'.)",
    "need_low_one":
        "{name} is {word}.",
    "need_low_many":
        "{names} are {word}.",
    "room_edit_rooms_gained_one":
        "{rooms} now looks after {things} too, starting full.",
    "room_edit_rooms_gained_many":
        "{rooms} now look after {things} too, starting full.",
    "room_edit_rooms_lost_one":
        "{rooms} no longer looks after {things}.",
    "room_edit_rooms_lost_many":
        "{rooms} no longer look after {things}.",

    "tidy_names_only":
        "I can only tidy names so far — say 'tidy names' and I'll give anyone "
        "sharing one a name of their own.",
}

# Live copy used at runtime: the lines above, with the keeper's own over them
# (load_announcements).
ANNOUNCEMENTS = dict(DEFAULT_ANNOUNCEMENTS)


def format_announcement(event_id, **kwargs):
    """Look up the template for `event_id` and format it with `kwargs`.

    Falls back to the default template if a user-edited template is
    malformed (KeyError on a missing placeholder, etc.). Returns "" for
    unknown event ids — caller should treat empty as "skip the announce".
    """
    template = ANNOUNCEMENTS.get(event_id, "")
    if not template:
        return ""
    try:
        return template.format(**kwargs)
    except (KeyError, IndexError, ValueError):
        default = DEFAULT_ANNOUNCEMENTS.get(event_id, "")
        if not default or default == template:
            return ""
        try:
            return default.format(**kwargs)
        except Exception:
            return ""


def is_silenced(event_id):
    """True when the player has deliberately emptied this message.

    Emptying a line means "don't say this to me", and nothing else can produce
    an empty value: ANNOUNCEMENTS starts as a copy of every shipped default, so
    a blank can only have come from the file. Deleting the line outright is a
    different act with a different answer -- the top-up puts it back, because a
    missing line reads as a gap rather than a decision.

    This exists because "" used to mean two incompatible things at once:
    "unknown message" and "the player cleared this on purpose". _say treated
    both as "fall back to the built-in copy", so clearing a line you didn't
    want to hear made the game say the original wording instead -- which looks
    exactly like your edit being ignored.
    """
    return event_id in ANNOUNCEMENTS and not (ANNOUNCEMENTS[event_id] or "").strip()


_OWN_LINES_HEADER = """\
# Your own wording for things the park says, one per line. The game's own
# wording is built in, so this file holds only the lines you change.
#
#   name_of_the_line: what you'd like it to say
#
# To hear nothing at all for a line, leave it empty after the colon.
# To go back to the game's wording, delete your line.
# Keep any {word in curly brackets}: the park fills those in.
# For more than one line in a message, write \\n where it should break.
"""


def _unflatten_template(template):
    r"""A line in the file is one line, so a break in a message is written \n
    there; this turns it into a real one."""
    return (template or "").replace("\\n", "\n")

# What each {placeholder} in a line stands for, for whoever rewords it. Keep in
# sync with the kwargs the call sites actually pass.
_ANNOUNCEMENT_DOCS = {
    "dym_verb": "{token} = the word you typed; {suggest} = closest known verb",
    "dym_verb_list": "{token} = the word you typed; {options} = the verb list",
    "dym_species": "{token} = the word you typed; {suggest} = closest animal",
    "dym_species_list": "{token} = the word you typed; {options} = animal list",
    "dym_meter": "{token} = the word you typed; {options} = closest meter name(s)",
    "dym_meter_none": "{token} = the word you typed; {hint} = the meters that exist",
    "dym_creature": "{token} = the word you typed; {options} = closest name(s)",
    "dym_room": "{token} = the word you typed; {options} = closest room name(s)",
    "dym_group": "{token} = the word you typed; {options} = closest group word(s)",
    "care_room_elsewhere":
        "{room_name} = the room they named; {verb} = refill / pet / care, "
        "whichever they said. Shown when you tend a room you aren't standing in",
    "breed_group_elsewhere":
        "{label} = the group they named; {here} = the room they're standing in. "
        "Shown when a breed group covers no one in the room you're in",
    "help_no_such_word":
        "{word} = what they asked help about. Shown for 'help <something I "
        "don't do>'",
    "teach_refused":
        "{word} = the word they tried to teach. Shown when it's a structural "
        "word ('the', 'a', 'to') that can never safely become a verb",
    "make_unknown_thing":
        "{thing} = the word they asked to make ('make a pond' -> pond). Shown "
        "when the make-word is known but the thing-word isn't yet",
    "dym_group_filter":
        "{token} = the describing word you typed inside a group "
        "('all the belovid ones'); {options} = closest group word(s)",
    "words_where": "{folder} = where the word files are; {n} = how many",
    "words_all_head": "{folder} = where the word files are",
    "here_but_nowhere": "(no placeholders)",
    "care_village_no_meters": "{place} = the village's name",
    "care_village_empty": "{place} = the village's name",
    "care_village_done":
        "{place} = the village's name; {reactions} = how they respond; "
        "{beloved} = who just became beloved (may be empty)",
    "direction_from_park": "{places} = where you can go from the park",
    "direction_from_room": "{here} = the room you're in; {places} = the others",
    "direction_nowhere": "(no placeholders)",
    "direction_area_here": "{here} = the room you're in; {area} = its area",
    "direction_area_here_unplaced":
        "{here} = the room you're in, which areas.txt doesn't mention",
    "direction_area_nearby":
        "{nearby} = the other rooms in your area, busiest first",
    "direction_area_others": "{others} = the other areas",
    "direction_area_all": "{areas} = every area in the park",
    "direction_area_park": "{areas} = every area in the park",
    "direction_area_howto_room": "(no placeholders)",
    "direction_area_howto_park": "(no placeholders)",
    "area_cannot_be_made_alone":
        "{example} = one of their real rooms; {area} = an example area name",
    "care_affection_elsewhere":
        "{rooms} = where those creatures are; {label} = the group they asked "
        "for (available, but it repeats the place when they named one)",
    "care_affection_narrowed": "{rooms} = rooms holding the rest of the group",
    "shrink_which_room": "(no placeholders)",
    "shrink_not_smaller": "{room} = the room; {count} = the size it already is",
    "shrink_occupied":
        "{room} = the room; {living} = how many live there (the floor)",
    "shrink_done":
        "{room} = the room; {count} = its new size; {refund} = a refund "
        "note, or empty",
    "shrink_done_snug":
        "{room} = the room; {count} = its new size; {refund} = a refund "
        "note, or empty",
    "shrink_refund": "{names} = the items handed back, e.g. '3 twigs'",
    "remove_which_room": "(no placeholders)",
    "remove_occupied":
        "{room} = the room; {living} = how many live there",
    "remove_sure": "{room} = the room",
    "creature_card_colours": "{colours} = their colours",
    "creature_card_disability": "{what} = the line from the animal's own list",
    "meet_line_disability": "{what} = the line from the animal's own list",
    "family_none": "{name} = whose; {what} = the word typed",
    "list_none": "{what} = who was asked for",
    "group_label_family": "{name} = whose; {what} = the word typed",
    "remove_done":
        "{room} = the room; {names} = everything handed back, or 'nothing'",
    "breed_room_nesting":
        "{count} = pairs still waiting their turn; {room} = the room",
    "area_set_done": "{room} = the room; {area} = the area it's now in",
    "area_set_moved":
        "{room} = the room; {old} = the area it left; {area} = the new one",
    "area_set_already": "{room} = the room; {area} = the area it was in",
    "area_set_no_area": "(no placeholders)",
    "area_set_not_in_a_room": "(no placeholders)",
    "area_set_no_such_room":
        "{ref} = what they typed; {rooms} = the rooms they do have",
    "area_set_failed": "{room} = the room that wasn't moved",
    "fuss_none": "(no placeholders) — shown instead of a 0%",
    "fuss_some": "{pct} = how recently they've been fussed over, 1-100",
    "move_group_where": "(no placeholders)",
    "move_group_nobody": "{label} = the group you named",
    "care_group_nobody": "{label} = the group you named",
    "care_group_done": "{label} = the group, {how} = how they each reacted",
    "expand_added": "{n} = how many, {s} = 's' unless one, {room}, {total}",
    "species_no_blurb": "{kinds} = the animal, plural",
    "species_no_blurb_but": "{kinds} = the animal, {example} = a line from their pool",
    "den_room_nudge": "{place} = what you call the den",
    "page_footer": "{page}, {pages}, {moves} = the paging words that work",
    "autobreed_park_on": "(no placeholders)",
    "autobreed_park_off": "(no placeholders)",
    "nicknames_yours": "{names} = your names and the rooms they mean",
    "nicknames_none": "(no placeholders)",
    "nicknames_none_live": "(no placeholders)",
    "nicknames_dead": "{names} = the names that point nowhere",
    "nickname_saved": "{nickname} = your name for it, {room} = its real name",
    "nickname_many_rooms": "{ref} = what you typed, {rooms} = the ones that matched",
    "nickname_no_such_room": "{ref} = what you typed, {rooms} = your rooms",
    "nickname_no_rooms_yet": "(no placeholders)",
    "teach_verb_done": "{word} = your word, {means} = what it points at",
    "teach_species_done": "{word} = your word, {kind} = the animal",
    "teach_unknown_meaning": "{means} = what you pointed it at, {word} = your word",
    "name_is_a_species": "{name} = the name you tried, {word} = the animal word",
    "name_is_a_room_type": "{name} = the name you tried",
    "name_is_a_group_word": "{name} = the name you tried, {word} = the group word",
    "carer_hint_breed": "{one}, {other} = the pair, {room}",
    "carer_hint_welcome": "{room}",
    "carer_hint_expand": "{room}",
    "carer_hint_care": "{room}, {meter} = what needs topping up",
    "village_empty": "{place} = what you call the village",
    "village_title": "{place} = what you call the village",
    "den_empty": "{place} = what you call the den",
    "den_title": "{place} = what you call the den",
    "care_species_none": "{kinds} = the animal, plural",
    "care_species_done": "{kind} = the animal, {how} = how they each reacted",
    "creature_card_lives_in": "{place} = the room, village or den they live in",
    "move_already_in_village": "{name}, {place} = what you call the village",
    "species_lives_in": "{places} = the rooms that welcome them",
    "edit_hint_care_word": "(no placeholders)",
    "edit_hint_litter_word": "(no placeholders)",
    "edit_hint_pace": "(no placeholders)",
    "edit_hint_name_style": "(no placeholders)",
    "edit_hint_litter_size": "(no placeholders)",
    "edit_hint_chance": "(no placeholders)",
    "edit_hint_sex_words": "(no placeholders)",
    "edit_hint_name": "(no placeholders)",
    "edit_hint_unknown_field": "(no placeholders)",
    "edit_hint_description": "(no placeholders)",
    "edit_hint_litter_bonus": "(no placeholders)",
    "edit_hint_meter_draw": "(no placeholders)",
    "forget_done": "{word} = filled in",
    "forget_builtin": "{word} = filled in",
    "forget_not_taught": "{word} = filled in",
    "taught_row_action": "{word}, {means} = filled in",
    "taught_row_creature": "{word}, {means} = filled in",
    "taught_batch_hint": "(no placeholders)",
    "taught_none": "(no placeholders)",
    "taught_list": "{rows} = filled in",
    "wordfile_actions": "(no placeholders)",
    "wordfile_everyone": "(no placeholders)",
    "wordfile_newcomers": "(no placeholders)",
    "wordfile_everywhere": "(no placeholders)",
    "wordfile_living": "(no placeholders)",
    "wordfile_what_each_does": "(no placeholders)",
    "wordfile_grouping": "(no placeholders)",
    "wordfile_politeness": "(no placeholders)",
    "wordfile_session": "(no placeholders)",
    "wordfile_questions": "(no placeholders)",
    "wordfile_groups": "(no placeholders)",
    "wordfile_rooms": "(no placeholders)",
    "wordfile_room_types": "(no placeholders)",
    "wordfile_meters": "(no placeholders)",
    "wordfile_create": "(no placeholders)",
    "wordfile_answers": "(no placeholders)",
    "wordfile_spellings": "(no placeholders)",
    "wordfile_views": "(no placeholders)",
    "wordfile_phrasings": "(no placeholders)",
    "wordfile_creature_nicknames": "{kind} = the animal",
    "walkthrough_recap": "{answers} = what you've said so far, one per line",
    "walkthrough_step_back": "(no placeholders)",
    "make_room_need_name": "(no placeholders)",
    "make_room_bad_name": "(no placeholders)",
    "make_room_name_taken": "{name} = the name you tried",
    "make_room_failed": "{why} = what went wrong",
    "make_animal_need_name": "(no placeholders)",
    "make_animal_bad_name": "(no placeholders)",
    "make_animal_name_taken": "{name} = the name you tried",
    "make_animal_failed": "{why} = what went wrong",
    "make_animal_restart": "(no placeholders)",
    "make_animal_restart_hint": "(no placeholders)",
    "make_animal_done": "{kinds} = plural name, {kind} = singular",
    "meters_overview_title": "(no placeholders)",
    "meters_overview_row": "{room}, {meters} = each thing you look after and how full it is",
    "meters_low_note": "{list} = which meters, in which rooms",
    "meters_all_topped_up": "(no placeholders)",
    "one_meter_title": "{meter} = the one you asked about",
    "one_meter_row": "{room}, {level} = how full it is",
    "one_meter_fill_hint": "{word} = what you called the meter",
    "species_catalog_title": "(no placeholders)",
    "species_catalog_row": "{kind} = the animal, {n} = how many, {places} = which rooms",
    "species_catalog_none": "(no placeholders)",
    "species_catalog_and_more": "{n} = how many more there were to name",
    "species_catalog_others": "{names} = the animals you do not keep yet",
    "adoptable_with_letter": "{letter}, {names} = the animals starting with it, {first} = the first of them",
    "adoptable_none_with_letter": "{letter} = the letter you asked for",
    "adoptable_already_keep": "{names} = the animals in your park",
    "adoptable_title": "{n} = how many you could welcome",
    "adoptable_row": "{letter}, {names} = the animals starting with it",
    "room_types_title": "(no placeholders)",
    "room_types_row": "{name} = the kind of room, {who} = who can live there, {cost} = what it takes to build",
    "room_types_no_animals": "(no placeholders) - stands in for {who} when nothing lives there yet",
    "catalog_and_more_kinds": "{n} = how many kinds were not listed",
    "meter_kinds_title": "(no placeholders)",
    "meter_kinds_row": "{name} = the kind of room, {labels} = what you look after in it",
    "settings_row": "{dial} = what you call it, {value} = what it is set to",
    "group_label_all": "{what} = the describing words and the noun, e.g. 'lonely adult cats'",
    "group_label_in": "{label} = the group, {where} = the room or place",
    "gift_from": "{thing} = the gift, {giver} = who gave it",
    "gifts_and_more": "{n} = how many more gifts there were",
    "company_group": "{who} = partner / friends / little ones, {names} = who they are",
    "company_just_a_count": "{n} = how many, {who} = what they are to them (too many to name)",
    "memorial_row": "{name}, {kind} = the animal, {note} = what they were to anyone (often empty)",
    "memorial_note": "{note} = the clause about gifts and who they were close to",
    "memorial_gift_from": "{giver} = who gave it, {thing} = the gift",
    "memorial_gift_given": "{thing} = the gift they were given",
    "breed_nowhere_for_group": "{label} = the group you asked to breed",
    "departure_grown_one": "{names} = who grew up and left",
    "departure_grown_many": "{n} = how many, {names} = who",
    "departure_and_others": "{n} = how many more names there were",
    "departure_see_memorial": "(no placeholders)",
    "meet_line": "{name}, {a} = a/an, {who} = their colouring and sex",
    "meet_line_with_personality": "{line} = the line above, {personality} = the personality they were born with",
    "expecting_title": "(no placeholders)",
    "expecting_row": "{a} = a/an, {kind} = the animal, {where}, {count}, {when}",
    "expecting_row_named":
        "{who} = both parents by name, {kind} = the animals (plural), "
        "{where}, {count}, {when}. Used whenever both parents can still be "
        "found; the plain 'expecting_row' covers the rest",
    "expecting_where": "{room} = which room they are in",
    "expecting_how_many": "{n} = how many babies are on the way",
    "expecting_how_many_plain":
        "{n} = how many babies are on the way, without the brackets -- the "
        "named row spends its brackets on the kind of animal",
    "expecting_when": "{when} = how long until they arrive",
    "help_menu_intro": "(no placeholders)",
    "help_menu_row": "{page} = the page's name; {about} = its help_about_ line",
    "help_menu_end": "(no placeholders)",
    "help_more": "(no placeholders)",
    "help_no_more": "(no placeholders)",
    "help_other_words": "{words} = every other word for the same command",
    "help_see_page": "{page} = the page it's on",
    "help_about_start": "(no placeholders)",
    "help_page_start": "{room}, {animal} = real ones from your park",
    "help_about_looking": "(no placeholders)",
    "help_page_looking": "{room}, {creature}, {animal} = real ones from your park",
    "help_about_caring": "(no placeholders)",
    "help_page_caring": "{room}, {creature}, {animal} = real ones from your park; {meet} = what to type for one of that kind's needs, {need} = that need",
    "help_about_families": "(no placeholders)",
    "help_page_families": "{room} = real ones from your park",
    "help_about_rooms": "(no placeholders)",
    "help_page_rooms": "{room} = real ones from your park",
    "help_about_things": "(no placeholders)",
    "help_page_things": "{room}, {creature} = real ones from your park",
    "help_about_making": "(no placeholders)",
    "help_page_making": "{animal} = real ones from your park",
    "help_about_words": "(no placeholders)",
    "help_page_words": "{room} = real ones from your park",
    "help_about_park": "(no placeholders)",
    "help_about_people": "(no placeholders)",
    "help_page_people": "(no placeholders)",
    "help_page_park": "(no placeholders)",
    "help_about_world": "(no placeholders)",
    "help_page_world": "(no placeholders)",
    "creature_line": "{name}, {a} = a/an, {mood}, {stage} = baby/adult/elder, "
                     "{sex}, {kind} = the animal, {age}, {fuss} = cuddles, "
                     "{tag} = the breeding note (often empty)",
    "creature_age_old": "{age} = how old they are ('3 days')",
    "breed_tag_soon": "{when} = how long until they're old enough",
    "breed_tag_too_old": "(no placeholders)",
    "room_heading": "{name}, {a} = a/an, {kind} = the room type, "
                    "{filled} = who's in it, {slots} = how many fit",
    "room_empty": "(no placeholders)",
    "room_care": "{meters} = each thing you look after, and how full it is",
    "autobreed_status_on": "(no placeholders)",
    "autobreed_room_on": "{room} = the room being switched on",
    "autobreed_room_off": "{room} = the room being switched off",
    "autobreed_room_follow":
        "{room} = the room handed back to the park; {word} = ON or OFF, which "
        "way the park is set",
    "autobreed_room_status_own_on":
        "{room} = the room asked about; {word} = ON or OFF",
    "autobreed_room_status_own_off":
        "{room} = the room asked about; {word} = ON or OFF",
    "autobreed_room_status_inherited_on":
        "{room} = the room asked about; {word} = ON or OFF (the park's answer)",
    "autobreed_room_status_inherited_off":
        "{room} = the room asked about; {word} = ON or OFF (the park's answer)",
    "autobreed_exceptions":
        "{parts} = the on-list and off-list, already joined into one readable "
        "phrase; {room} = one of those rooms",
    "move_left_behind":
        "{names} = who stayed; {rooms} = where; {first} = the first of them",
    "autobreed_rooms_on": "{rooms} = rooms switched on by themselves",
    "autobreed_rooms_off": "{rooms} = rooms switched off by themselves",
    "autobreed_no_such_room":
        "{name} = the room name they typed; {rooms} = the rooms that do exist",
    "autobreed_status_off": "(no placeholders)",
    "room_glance_who": "{who} = the kinds and how many, e.g. '282 tribbles'",
    "room_glance_all_well": "(no placeholders)",
    "room_glance_needs": "{n} = how many need attention; {name} = the lowest",
    "room_glance_needs_one": "{name} = the one who needs attention",
    "room_glance_needs_many": "{name} = the one lowest of all",
    "room_glance_more": "{room} = the room's name",
    "tidy_names_none": "(no placeholders)",
    "tidy_names_done": "{n} = how many were renamed; {word} = name/names",
    "tidy_names_done_partial":
        "{n} = how many were renamed; {word} = name/names. Used instead of "
        "tidy_names_done when some were left sharing.",
    "tidy_names_left": "{n} = how many are still sharing a name",
    "tidy_names_exhausted": "{n} = how many are still sharing a name",
    "tidy_names_shadow_more": "{n} = how many more wore a room's name",
    "tidy_names_group": "{count} = how many shared it; {name} = the shared name",
    "tidy_names_more": "{n} = how many more shared names there were",
    "tidy_names_shadow": "{old}, {new} = the creature's names; {room} = the room",
    "tidy_names_only": "(no placeholders)",

    # ---- the twenty recovered above ----
    "adopt_what": "{n}",
    "breed_none_yet": "(no placeholders)",
    "breed_which": "{first}; {options}",
    "build_which": "{options}",
    "edit_all_is_type": "{kind}; {rooms}",
    "edit_no_room": "{options}; {token}",
    "edit_no_target": "{crit}; {rooms}; {token}",
    "edit_room_or_type": "{kind}; {token}",
    "edit_type_confirm": "{kind}; {rooms}; {token}",
    "edit_which_kind": "{name}",
    "expand_no_slots": "{place}",
    "expand_none_yet": "(no placeholders)",
    "expand_which": "{first}; {options}",
    "nothing_to_finish": "(no placeholders)",
    "room_edit_ask": "{current}; {room}; {thing}",
    "room_edit_bad": "{hint}; {thing}",
    "room_edit_done": "{room}",
    "room_edit_menu": "{options}; {room}",
    "room_edit_saved": "{room}; {thing}",
    "room_edit_unknown": "{options}",
    "need_low_one": "{name}; {word}",
    "need_low_many": "{names}; {word}",
    "room_edit_rooms_gained_one": "{rooms}; {things}",
    "room_edit_rooms_gained_many": "{rooms}; {things}",
    "room_edit_rooms_lost_one": "{rooms}; {things}",
    "room_edit_rooms_lost_many": "{rooms}; {things}",
    "miss_actions_hint": "(no placeholders)",
    "miss_creature_generic": "{token} = the word you typed",
    "miss_room_none_yet": "{token} = the word you typed",
    "miss_room_list": "{token} = the word you typed; {options} = your room names",
    "miss_look_near_room": "{token} = the word you typed; {options} = near room(s)",
    "miss_look": "{token} = the word you typed; {hint} = the 'you can:' line",
    "miss_move_no_room": "{token} = the room name you typed",
    "miss_room_simple": "{token} = the room name you typed",
    "expand_which_of_kind":
        "{token} = the kind word they typed; {rooms} = your rooms of that "
        "kind; {first} = one of them, for the example",
    "miss_list": "{token} = the word you typed",
    "no_command": "{text} = what you typed; {hint} = the 'you can:' line",
    "not_understood": "{text} = what you typed; {hint} = the 'you can:' line",
    "say_move_syntax": "(no placeholders)",
    "move_to_where":
        "{creature} = who to move; {sample} = one real room name; "
        "{places} = every room + 'the village' + 'the den'",
    "world_voice_name": "(no placeholders)",
    "world_voice_arrival":
        "{arrivals} = newcomers grouped by room, each as 'name (species)' "
        "('Pepper (cat) and Sage (cat) in Cozy Room'); {names} = a plain "
        "comma list of just the names, still available for a simpler wording",
    # Status-line pieces (one creature look)
    "status_age_just_born": "(no placeholders)",
    "status_age":
        "{age} = human-readable duration (e.g. '1 day 2 hours')",
    "status_still_young":
        "{remaining} = time until this one can pair/breed (e.g. '3 hours')",
    "status_elder_retired": "{stage}",
    "status_beloved": "(no placeholders)",
    "rooms_overview_none": "(no placeholders)",
    "species_profile_footer": "{name} = the animal's name, singular",
    "species_list_and_more": "{n} = how many more there are to hear",
    "setting_value_beside_park": "(no placeholders)",
    "settings_bad_folder": "{reason} = what went wrong, in the system's words",
    "save_was_unreadable": "{kept} = the name of the kept file",
    "restore_which": "(no placeholders)",
    "restore_no_match": "{typed} = what they asked for",
    "restore_several": "{typed} = what they asked for",
    "restore_done":
        "{when} = when the copy was made; {rooms}/{animals} = how many; "
        "{roomword}/{animalword} = room(s)/animal(s); {village} = the village "
        "part or nothing; {kept} = the name of the copy of the OLD park",
    "restore_unreadable": "{when} = when that copy was made",
    "restore_failed": "{reason} = what went wrong, in the system's words",
    "backups_none": "(no placeholders)",
    "backups_header": "{count} = how many copies there are",
    "backups_row":
        "{when} = when it was made; {rooms}/{animals} = how many; "
        "{roomword}/{animalword} = room(s)/animal(s); {village} = the village "
        "part, or nothing",
    "backups_village": "{n} = how many; {village_name} = what it's called",
    "backups_unreadable_row":
        "{num} = its number, to bring it back; {when} = when it was made",
    "nickname_forgotten": "{nickname}; {room}",
    "leave_what": "{what}",
    "pause_what": "(no placeholders)",
    "remove_kept": "(no placeholders)",
    "edit_carry_on": "(no placeholders)",
    "edit_room_for_anybody": "{room}",
    "edit_name_taken": "(no placeholders)",
    "need_name_taken": "(no placeholders)",
    "make_room_unknown_animal": "{who}; {options}",
    "breed_some_in_den": "{names}; {den}",
    "build_spent_treasure": "{thing}",
    "remove_kept_things": "{things}",
    "expand_any_common": "{room}",
    "needs_room_row": "{word}; {who}",
    "name_is_a_place": "{name}",
    "setting_nobody_uses": "{how}",
    "adopt_none": "(no placeholders)",
    "group_name_unknown": "{who}",
    "joined_unknown": "{part}",
    "need_ask_stage": "{names}",
    "stage_for": "{name}; {time}",
    "stage_end_wild": "(no placeholders)",
    "stage_name_short": "(no placeholders)",
    "stage_name_taken": "{name}",
    "stage_name_a_word": "{name}",
    "stage_end_stay": "(no placeholders)",
    "word_then": "(no placeholders)",
    "stages_no_babies": "(no placeholders)",
    "stage_babies": "(no placeholders)",
    "stage_end_same": "{name}",
    "stage_end_new": "{name}",
    "stage_ask_name": "(no placeholders)",
    "stage_ask_where": "{names}",
    "stage_ask_same": "(no placeholders)",
    "need_ask_time_plain": "(no placeholders)",
    "stage_next_is": "{next}; {name}",
    "stage_which_part": "{name}",
    "word_to": "(no placeholders)",
    "stage_moved": "{names}; {path}",
    "away_stages": "{what}",
    "stage_after": "{name}; {was}",
    "stage_anew": "{names}",
    "edit_stages_ask": "{whose}; {life}",
    "stages_now": "{life}",
    "edit_need_only": "{stage}",
    "stage_ask_time": "{name}",
    "stage_ask_babies": "{name}",
    "stage_ask_mother": "{name}",
    "stage_ask_next": "{name}",
    "stage_removed": "{old}; {new}",
    "stage_needs_gone": "{needs}",
    "stage_ask_back": "{names}",
    "people_password": "{name}; {password}",
    "people_owner": "{name}",
    "people_owner_only": "{owner}",
    "people_is_you": "(no placeholders)",
    "people_already": "{name}",
    "people_shared_on": "(no placeholders)",
    "people_shared_off": "(no placeholders)",
    "people_stopped": "{name}",
    "people_now_can": "{name}; {what}",
    "people_now_cannot": "{name}; {what}",
    "people_out": "{name}",
    "people_row": "{name}; {and_may}; {waiting}",
    "people_stopped_shared": "(no placeholders)",
    "people_may": "{what}",
    "people_waiting": "(no placeholders)",
    "not_yours": "(no placeholders)",
    "dig_most_at_once": "{n} = how many it dug before stopping",
    "edit_which_room": "{options}",
    "report_ask": "(no placeholders)",
    "report_show": "{report}",
    "report_sent": "(no placeholders)",
    "report_kept": "(no placeholders)",
    "report_dropped": "(no placeholders)",
    "stage_ask_tucked": "{name}",
    "stage_tucked": "(no placeholders)",
    "tucked_company": "{what}",
    "room_tucked": "{what}",
    "tucked_news": "{what}",
    "tucked_named": "{names}; {stage}",
    "tucked_some": "{n}; {kind}; {stage}",
    "tucked_where": "{place}; {what}",
    "tucked_when": "{time}",
    "tucked_waiting": "(no placeholders)",
    "tucked_safe": "(no placeholders)",
    "tucked_soon": "(no placeholders)",
    "word_twins": "(no placeholders)",
    "word_triplets": "(no placeholders)",
    "word_quadruplets": "(no placeholders)",
    "born_together": "{names}; {twins}",
    "born_together_news": "{who}",
    "born_together_more": "{n}",
    "edit_hint_birth_most": "(no placeholders)",
    "word_from_one_birth": "{n}",
    "save_opened_a_copy":
        "{when} = when the copy it opened was made; {kept} = the name of the "
        "kept file",
    "backups_and_more": "{n} = how many more are not listed",
    "rooms_overview_header":
        "{count} = how many rooms in the park",
    "rooms_overview_title":
        "The survey's title; the count is added automatically as 'Rooms (N)'",
    "rooms_overview_expecting_when":
        "{n} = how many pairs; {pairword} = is/are; {remaining} = until the "
        "first is due",
    "rooms_overview_expecting_now": "{n} = how many pairs; {pairword} = is/are",
    "breed_resting_when": "{remaining} = until the first pair can breed again",
    "rooms_overview_expecting":
        "{n} = how many pairs are expecting; {pairword} = 'pair is' / 'pairs "
        "are' to match",
    "rooms_overview_room":
        "{name} = the room's name; {type} = its type id "
        "('indoor', 'aviary', ...); {filled} = creatures in it; "
        "{cap} = slot count; {residents} = species roll-call or 'empty'",
    "rooms_overview_room_lonely":
        "{lonely} = how many creatures in this room are short on affection",
    "rooms_overview_attention":
        "{where} = the rooms whose meters are running low, busiest first "
        "(at most three, then 'and N more'). Somewhere to go, not a tally.",
    "rooms_overview_village_one": "{place} = the village's name",
    "rooms_overview_village_many":
        "{place} = the village's name; {count} = villagers (>1; the _one "
        "variant is used at 1)",
    "rooms_overview_den_one": "{place} = the den's name",
    "rooms_overview_den_many":
        "{place} = the den's name; {count} = little ones in the den (>1)",
    "rooms_overview_footer":
        "{room} = a room the player actually has (the first one), for the "
        "'look at ...' example",
    # Adopt refusals + welcome
    "adopt_no_room_called":
        "{into} = what the player typed as the room; "
        "{word_pl} = species plural ('rabbits')",
    "adopt_room_species_wrong":
        "{room_name} = the target room's name; {word} = species word "
        "('rabbit'); {word_pl} = species plural ('rabbits')",
    "adopt_room_full_one":
        "{room_name} = the target room's name",
    "adopt_room_full_none":
        "{room_name} = the target room's name",
    "adopt_welcomed":
        "{names} = the new pair's names joined by ' and '; "
        "{word_pl} = species plural; {room_name} = the welcoming room",
    "adopt_welcomed_some":
        "{names} = who came; {what} = how many of what; {room_name} = where",
    "adopt_how_many":
        "{n} = how many; {sex} = boy or girl word, or nothing; {kind} = the "
        "animal",
    "adopt_room_too_small":
        "{room_name} = the room; {free} = spaces left; {n} = how many; "
        "{word_pl} = the animals; {more} = spaces needed",
    "move_group_elsewhere":
        "{label} = the group; {here} = this room; {rooms} = where they are; "
        "{label_low} = the group; {dest} = where to",
    "need_dym": "{token} = the name typed; {options} = close names",
    "make_species_more_disabilities": "(no placeholders)",
    "need_learning": "{need} = what they learn; {state} = how it's going",
    "train_nothing": "{room} = this room",
    "dym_piece_of_a_word":
        "{token} = the word typed; {options} = the whole words it's part of",
    "need_not_here": "{token} = the name typed; {room} = this room",
    "edit_now_family_mult": "{n} = how many times",
    "edit_hint_family_mult": "(no placeholders)",
    "adopt_no_space_here":
        "{n} = how many; {word} = species word; {word_pl} = species plural",
    "adopt_no_home_ready":
        "{word} = species word; {word_pl} = species plural; "
        "{species} = the raw species phrase the player typed",
    "adopt_room_species_letlive":
        "{room_name} = the target room; {word} = species word; "
        "{word_pl} = species plural. Shown when the room's TYPE could host "
        "them but they're not on its guest list yet.",
    # 'Let ... live' placeholders
    "letlive_done":
        "{word_pl} = species plural; {room_name} = the room; {word} = species "
        "word ('mouse')",
    "letlive_already":
        "{word_pl} = species plural; {room_name} = the room; {word} = species "
        "word",
    "letlive_wrong_type":
        "{room_name} = the room; {a_type} = the room's type name ('a glade'); "
        "{word_pl} = species plural; {word_cap} = species plural capitalised; "
        "{good} = the room types that DO suit them, joined readably",
    "letlive_no_room": "{word_pl} = species plural",
    "letlive_which_species": "{room} = what the player typed as the room",
    "letlive_no_change": "{word_pl} = species plural; {room_name} = the room",
    "move_room_species_letlive":
        "{room_name} = the target room; {word_pl} = species plural. Shown when "
        "the room's TYPE could host them but they're not on its guest list yet.",
    "move_room_species_wrong":
        "{room_name} = the target room; {word_pl} = species plural",
    # 'You are here' placeholders
    "memorial_title": "(no placeholders)",
    "memorial_title_search": "{query} = what they searched for",
    "memorial_empty": "(no placeholders)",
    "memorial_no_match": "{query} = what they searched for",
    "memorial_gift": "{thing} = the gift they were given",
    "memorial_close": "{who} = who they were close to, already joined",
    "group_filter_unknown": "{token} = the word in the group phrase that didn't land",
    "rooms_overview_empty": "{n} = how many rooms are empty, {names} = their names,"
                            " {word} = room/rooms. One line, last, so they don't"
                            " bury the rooms with animals in them.",
    "care_others_settle": "{lead} = two named reactions, {n} = how many more"
                          " were tended. No mood word on the end: it read as a"
                          " claim about every one of them.",
    "care_now_beloved": "{who} = the names, {verb} = is/are",
    "care_now_beloved_many": "{who} = two names, {n} = how many more",
    "care_no_longer_lonely": "{who} = the names, {verb} = is/are. Fires when"
                             " someone stops being lonely -- the twin of the"
                             " beloved callout.",
    "care_no_longer_lonely_many": "{who} = two names, {n} = how many more",
    "bond_now_beloved": "{name} = the creature, {word} = your closeness word "
                        "for the closest tier (park_words/how_close.txt)",
    "bond_deepened": "{name} = the creature; {word} = the new bond word",
    "bond_first_touch": "{name} = the creature",
    "bond_line": "{name} = the creature; {word} = the bond word for this keeper",
    "give_given":
        "{name} = the creature; {thing} = what was given; {desc} = that "
        "thing's own description (may be empty)",
    "keep_kept":
        "{thing} = what you put down; {room} = the room's name; {desc} = that "
        "thing's own description (may be empty)",
    "keep_placed":
        "{thing} = what you put down; {relation} = the relation word AS YOU "
        "TYPED IT; {holder} = the thing it went on/in/under; {room} = the "
        "room; {desc} = the thing's own description (may be empty)",
    "keep_spot_taken":
        "{holder} = the thing that is full; {things} = what is already there; "
        "{relation} = your word for the relation; {thing} = what you were "
        "putting down; {free} = the spots still free on it, from your own "
        "relations.txt; {room} = the room",
    "keep_nothing_to_keep": "no placeholders",
    "keep_no_such_thing":
        "{thing} = what you asked for; {things} = everything you do have",
    "keep_none_left": "{thing} = the thing they've run out of",
    "keep_no_such_room": "{room} = the words you used for the room",
    "keep_things_more":
        "{things} = the first few, already joined up; {n} = how many more "
        "were not named",
    "take_no_such_thing":
        "{thing} = what you asked for; {things} = a few you do have",
    "say_keep_syntax": "no placeholders",
    "take_taken": "{thing} = what you picked up; {room} = the room's name",
    "take_room_empty": "{room} = the room's name",
    "take_not_in_room":
        "{thing} = what you asked for; {room} = the room's name; "
        "{things} = what is actually in there",
    "say_take_syntax": "no placeholders",
    "room_things": "{things} = the things in the room, already joined up",
    "room_thing_placed":
        "{thing} = the thing; {relation} = where it sits, in the words the "
        "player typed; {holder} = what it sits on/in/under",
    "room_things_more":
        "{things} = the first few, already joined up; {n} = how many more "
        "were not named",
    "give_last_one": "{thing} = what was given (appended when none are left)",
    "say_give_syntax": "(no placeholders)",
    "give_nothing_to_give": "(no placeholders)",
    "give_no_such_thing":
        "{thing} = what they asked for; {things} = what they actually have",
    "give_none_left": "{thing} = the thing they've run out of",
    "give_no_such_creature": "{name} = the name they typed",
    "dym_gift": "{token} = what they typed; {options} = the near matches",
    "things_title": "(no placeholders)",
    "gifts_held":
        "{gifts} = the creature's gifts, already joined into one readable list",
    "company_here":
        "{who} = who is here with them (partner / friends / family), already "
        "joined into one readable list",
    "bonds_title": "{place} = the room, the village or the den",
    "bonds_pairs":
        "{pairs} = the partnerships standing here, each already naming any of "
        "their little ones who are here too",
    "bonds_pairs_more": "{n} = how many more pairs there were than were named",
    "bonds_company":
        "{n} = how many here have someone they know nearby; {total} = how many "
        "are here altogether",
    "bonds_alone_here": "{names} = who here has nobody they know with them",
    "bonds_alone_more": "{n} = how many more were on their own than were named",
    "bonds_nobody_alone": "(no placeholders)",
    "bonds_empty": "{place} = the place you asked about",
    "bonds_park_empty": "(no placeholders)",
    "bonds_park_none": "(no placeholders)",
    "bonds_park_title": "{n} = how many are on their own across the whole park",
    "bonds_alone_remedy":
        "{name} = who is on their own; {place} = where they are; {who} = their "
        "people and where THEY are, so you know who to bring",
    "bonds_alone_no_kin":
        "{name} = who is on their own; {place} = where they are (they have no "
        "partner, family or friends anywhere yet)",
    "bonds_park_more":
        "{n} = how many more were on their own than were named",
    "bonds_no_such_place": "{name} = the place name they typed",
    "emote_ack": "{emote} = the word the player typed (purr, smile, ...)",
    "emote_ack_here":
        "{emote} = the word typed; {room_name} = the room they're standing in",
    "here_entered": "{room_name} = the room stepped into",
    "here_entered_park": "(no placeholders)",
    "dig_not_in_park": "(no placeholders)",
    "build_not_in_park": "(no placeholders)",
    "here_left": "{room_name} = the room stepped out of",
    "here_already_park": "(no placeholders)",
    "here_where_room": "{room_name} = the room you're standing in",
    "here_where_park": "(no placeholders)",
    "here_go_where":
        "{options} = your room names joined by ', '; {first} = the first one",
    "here_go_none": "(no placeholders)",
    "here_go_no_room": "{room} = what the player typed as the room",
    "care_here_park":
        "{verb} = the verb to suggest ('refill' / 'pet' / 'care'), matched to "
        "what the player typed",
    "care_den_no_meters": "{place} = the den's name",
    "care_den_empty": "{place} = the den's name",
    "care_den_done":
        "{place} = the den's name; {reactions} = the little ones' reactions "
        "phrase; {beloved} = a beloved-callout tail (may be empty)",
    "den_countdown":
        "{remaining} = human time left before this little one grows up "
        "('1 day 2 hours')",
    "den_countdown_ready": "(no placeholders)",
    # Round D placeholders
    "dig_no_digs_left": "(no placeholders)",
    "dig_nothing_found": "(no placeholders)",
    "dig_report_one":
        "{haul} = the comma list of items ('3 stone, 1 twig')",
    "dig_report_many":
        "{digs_done} = how many times you dug; {haul} = comma list of items",
    "dig_haul_entry":
        "{n} = how many of this one; {name} = the item, already pluralised",
    "dig_found_treasure":
        "{name} = the treasure; {description} = what it is",
    "dig_found_more":
        "{n} = how many more treasures went unnamed",
    "refill_no_meters": "(no placeholders)",
    "refill_meters_list":
        "{names} = comma-and list of meter names ('Food, Water, and Nest')",
    "refill_no_rooms": "(no placeholders)",
    "room_is_full": "(no placeholders)",
    "no_pairs_expecting": "(no placeholders)",
    "list_no_rooms": "(no placeholders)",
    "catalog_no_animals": "(no placeholders)",
    "catalog_no_room_types": "(no placeholders)",
    "catalog_no_meters": "(no placeholders)",
    "blurb_nothing_yet": "(no placeholders)",
    "name_blank": "(no placeholders)",
    "rename_need_new_name": "(no placeholders)",
    "teach_syntax": "(no placeholders)",
    "forget_syntax": "(no placeholders)",
    "edit_no_changes": "(no placeholders)",
    "walkthrough_left": "(no placeholders)",
    "edit_left": "(no placeholders)",
    "walkthrough_kept": "{name} = 'the moth'; {short} = 'moth'",
    "draft_an_animal": "(no placeholders)",
    "draft_a_room": "(no placeholders)",
    "draft_no_name": "{a_kind} = 'an animal' or 'a kind of room'",
    "draft_same_name": "{name} = the name both have",
    "draft_discarded": "{name} = what was thrown away; {n} = how many answers",
    "draft_nothing_to_discard": "(no placeholders)",
    "unfinished_none": "(no placeholders)",
    "unfinished_row":
        "{name}; {kind} = animal or room; {done}, {total} = questions; "
        "{by} = who answered, may be empty",
    "unfinished_by": "{who} = everyone who has answered",
    "unfinished_list": "{rows} = one line each; {name} = the first one",
    "unfinished_which": "{names} = every half-made one",
    "carry_on_took_over": "{who} = who had it open; {name} = what it is",
    "walkthrough_recap_room": "{answers} = what's been said so far",
    "say_rename_syntax": "(no placeholders)",
    "say_convert_syntax": "(no placeholders)",
    "edit_which": "(no placeholders)",
    "edit_no_critter": "{token} = what you typed; {options} = your critters",
    "edit_menu": "{critter} = the animal; {options} = the changeable things",
    "edit_ask": "{critters} = the animals; {thing} = what's changing; {current} = now",
    "edit_unknown_field": "{options} = the changeable things",
    "edit_saved": "{critters} = the animals; {thing} = what you changed",
    "edit_done": "{critter} = the animal",
    "edit_bad_value": "{thing} = what's changing; {hint} = what to try",
    "welcome_home": "(no placeholders)",
    "new_game_started": "(no placeholders)",
    "reset_confirm": "(no placeholders) -- what you're asked before a wipe. "
                     "Reset is the only thing here that playing on can't "
                     "undo, so this is the last word before it happens.",
    "reset_done_kept": "{backup} = the filename the old park was copied to, "
                       "sitting next to the save. Say WHERE it is: a copy "
                       "nobody can find is no comfort at all.",
    "reset_done": "(no placeholders) -- the wipe happened but no copy could be "
                  "made (a brand-new park with nothing in it yet, or the copy "
                  "failed). A backup problem never stops the reset.",
    "time_paused": "(no placeholders)",
    "time_resumed": "(no placeholders)",
    "time_already_paused": "(no placeholders)",
    "time_already_running": "(no placeholders)",
    "sounds_muted": "(no placeholders)",
    "sounds_unmuted": "(no placeholders)",
    "auto_breeding_off": "(no placeholders)",
    "auto_breeding_on": "(no placeholders)",
    "make_room_ask_recipe": "(no placeholders)",
    "make_species_retry": "{hint} - why the answer couldn't be read",
    "make_species_name_shared": "{name}, {plural}",
    "rename_name_is_little_word": "{name} - the name that was asked for",
    "rename_room_name_taken": "{name} - the room already using it",
    "rename_creature_name_taken": "{name} - the creature already using it",
    "rename_ask_new_name": "{name} - what it's called right now",
    "rename_rooms_too": "{rooms} - your room names, comma-separated",
    "rename_one_of_several":
        "{count}, {old_name}, {new_name}, {left} - how many still share it, "
        "{shares} - 'shares' or 'share'",
    "move_none_needed": "{place} - where they already are",
    "move_group_done": "{names}, {place}",
    "move_group_no_room": "{names}, {place}",
    "move_group_wrong_species": "{place}, {names}",
    "move_group_failed": "{names}",
    "move_no_such_room": "{token} - the room name that was typed",
    "move_already_there": "{name}, {room_name}",
    "move_welcomed_in": "{name}, {place} - where they came from, {room_name}",
    "move_still_nursing": "{name}",
    "move_failed": "{name}, {reason}",
    "care_group_not_rooms": "(no placeholders)",
    "care_group_meters_done": "{names} - the rooms that were refilled",
    "care_meter_topped_up_everywhere": "{meter}, {count}, {places}",
    "care_meter_full_now": "{meter}, {room_name}",
    "care_room_no_meters": "{room_name}",
    "care_room_nothing_yet": "{room_name}",
    "care_was_lonely_beat": "(no placeholders)",
    "care_meters_none_yet": "(no placeholders)",
    "make_room_recipe_unknown": "{item} = what they typed",
    "make_room_recipe_unknown_near": "{item} = what they typed, {near} = the "
                                     "closest real item",
    "make_room_recipe_empty": "(no placeholders)",
    "status_need":
        "{label} = the need's name from the species' needs.txt; "
        "{state} = the word for where it stands, also from that file",
    "check_rules_all_well":
        "{count} = how many rule files were read",
    "check_rules_header":
        "{count} = files read; {bad} = how many had a problem",
    "check_rules_problem":
        "{where} = whose file; {what} = what is wrong; "
        "{fix} = what to do about it",
    "check_rules_bad_duration":
        "said when a 'runs out after' line cannot be read as a length "
        "of time",
    "check_rules_moments_file":
        "what to call moments.txt when naming it in a complaint",
    "need_affection_label":
        "what the petting need is CALLED in a creature's detail view. "
        "{action} = the species' own care_action_label (Pet, Mist, Visit, "
        "Tend), so a snail reads 'Misting' and a cat 'Petting'",
    "need_affection_full":
        "the word for a creature who has had plenty of fuss",
    "need_affection_low":
        "the word for a creature who could do with some fuss",
    "need_affection_empty":
        "the word for a creature who has gone a long while unpetted",
    "need_tended": "{done} = the past-tense word from the species' needs.txt "
        "('Brushed'); {who} = who you did it to",
    "need_nobody": "{room} = where you are",
    "need_nowhere": "(no placeholders)",
    "need_and_more": "{n} = how many more went unnamed",
    "make_species_ask_needs":
        "(no placeholders) -- the walkthrough question for what a species "
        "needs looking after, beyond petting",
    "critter_bad_duration": "(no placeholders)",
    "critter_life_pace_note": "{pace} = the multiplier, {direction} = "
                              "'slower' or 'faster'",
    "settings_header": "(no placeholders)",
    "settings_header_all": "(no placeholders)",
    "settings_how_to_change_all": "(no placeholders)",
    "settings_how_to_change": "(no placeholders)",
    "paging_nothing_open": "{word} = the paging word they said",
    "settings_ask": "{thing} = the dial's name, {current} = what it is now",
    "settings_which": "{options} = the dial names the partial name could mean",
    "settings_changed": "{thing} = the dial's name, {value} = its new value",
    "settings_left": "(no placeholders)",
    "settings_need_value": "(no placeholders)",
    "settings_bad_duration": "(no placeholders)",
    "teach_setting_done": "{word}, {thing}",
    "teach_noise_done": "{word}, {thing}",
    "mute_which": "{options}",
    "unmute_which": "{options}",
    "mute_unknown": "{options}, {what}",
    "others_muted": "(no placeholders)",
    "others_unmuted": "(no placeholders)",
    "teach_setting_already": "{word}, {thing}",
    "teach_setting_taken": "{word}, {thing}",
    "settings_bad_onoff": "(no placeholders)",
    "setting_value_on": "(no placeholders)",
    "setting_value_off": "(no placeholders)",
    "settings_bad_number": "(no placeholders)",
    "settings_bad_chance": "(no placeholders)",
    "settings_bad_count": "(no placeholders)",
    "settings_bad_scale": "(no placeholders)",
    "pair_formed_one": "{cat_a_name}, {cat_b_name}, {room_name}",
    "friendship_formed_one": "{cat_a_name} = one of them, {cat_b_name} = the "
                             "other, {room_name} = where they live",
    "friendship_formed_many": "{friend_descriptions} = the new friendships, "
                              "already joined into a list and capped",
    "pair_formed_many": "{pair_descriptions}",
    "emote_with_more": "When an emote has something after it ('purr at Piper'). The park knows the word -- it just cannot aim it -- so this says so and points at the teach that makes it real, instead of claiming not to know a word it just used.",
    "unteachable_word": "When a line starts with a joining word ('the night sky'). These can never be taught as commands, so this does not offer to -- offering and then refusing is how a park once ended up with 'the' learned as a verb.",
    "here_entered_with": "When you walk to a CREATURE rather than a room -- 'go to Thatcher'. Names the room you arrived in and who you came for, because you asked for them, not for the room.",
    "ambiguous_which": "When a name matches more than one thing, so the park asks which. Naming one of them re-runs your command. {kind} = creature or room, {options} = the ones it matched.",
    "ambiguous_or_all": "Added to the question above ONLY for verbs where acting on every match makes sense. It is left off when you are going somewhere -- you can only stand in one room, and offering 'all' there was a word the park could not then answer.",
    "make_species_already_have": "When you ask to make an animal the park already has. Says so, and starts a new-KIND walkthrough that shows you what the existing one is at each step. It never edits the existing animal. {critter} / {plural} = the one you named.",
    "make_species_based_current": "Added to each question during that walkthrough: what the animal you based it on has for this field right now. Borrowed from the edit flow, which is where the shape comes from. Left off entirely when there is nothing useful to show.",
    "needs_room": "Bare 'needs': what is RUNNING LOW in the room you are standing in. Deliberately not everything -- a room listing carrying every need for every animal is the wall the roll-call caps exist to prevent.",
    "needs_one_row": "'needs <a name>', a line for each need. {word} = what to type, {name}, {need}, {state} = how it's doing.",
    "needs_species_row": "'needs <an animal>', a line for each need. {word} = what to type, {need}, {time} = how long it lasts.",
    "needs_species_taught": "...for a need you teach, which never runs out. {word}, {need}.",
    "word_taken_command": "Why a word can't have a new meaning: it's one of the park's own. {word}.",
    "word_taken_need": "...it's how you meet a need. {word}, {kinds} = the animals, {kind} = one of them.",
    "word_taken_fuss": "...it's how you give a fuss, to anybody. {word}.",
    "teach_already_fuss": "Teaching a word as a fuss when it is one. {why} = the line above.",
    "word_taken_meter": "...it's how you top up something in a room. {word}, {meter}.",
    "word_taken_taught": "...you taught it as something else. {word}, {means}.",
    "teach_taken": "Teaching a word that's taken. {why} = one of the word_taken_ lines, {means} = what you wanted it to mean.",
    "teach_longer_kept": "After teaching a word that starts a longer one an animal's need uses. {words} = the longer ones.",
    "need_word_taken": "Making or editing an animal: the word for a need is taken. {word}, {need}, {why}.",
    "word_job_fuss": "What a word already does for this animal: the fuss.",
    "word_job_need": "...or one of its needs. {need}.",
    "word_job_same": "Why a word is taken: this animal already uses it. {job} = one of the two above.",
    "check_rules_two_jobs": "'check my rules': one word doing two things for an animal. {where} = the animal, {word}, {needs}.",
    "care_word_taken": "Making or editing an animal: the word for giving it a fuss is taken. {why}.",
    "check_rules_taught_unused": "'check my rules': a taught word that can't work. {word}, {means}, {why}.",
    "check_rules_need_word": "'check my rules': a need whose word can't work. {where} = the animal, {need}, {why}.",
    "edit_need_row": "A need while editing. {need}, {word} = what you type, {time} = how long it lasts.",
    "edit_need_row_taught": "...for a need you teach. {need}, {word}.",
    "edit_needs_ask": "Editing an animal's needs. {whose} = the animals, {needs} = what they need.",
    "edit_did": "After changing one thing. {what} = what was done.",
    "edit_changed": "{old}, {new}.",
    "edit_added": "{what} = what was added.",
    "edit_removed": "{what} = what went.",
    "edit_list_ask": "Editing a list: colours, names and so on. {whose}, {thing}, {items}, {more} = the line below, or nothing.",
    "edit_list_more": "When a list is long. {n} = how many are left.",
    "edit_need_which": "After picking one need, and hearing it. (no placeholders)",
    "edit_one_missing": "Changing or removing something that isn't in the list. {word}.",
    "edit_one_last": "Removing the last thing in a list. (no placeholders)",
    "edit_list_first": "Editing a list with nothing in it. {whose}.",
    "edit_walk_add": "After 'add one'. (no placeholders)",
    "edit_walk_which": "After 'change one' or 'take one away'. (no placeholders)",
    "edit_walk_instead": "After picking the one to change. {old}.",
    "edit_walk_maybe": "When an answer isn't one of the ones there. {new}.",
    "need_ask_what": "The first question about a new need. (no placeholders)",
    "need_ask_what_short": "When that was too long. (no placeholders)",
    "need_ask_word": "The word you type for a need. {need}.",
    "need_ask_runs_out": "Whether a need runs down or is taught. (no placeholders)",
    "need_ask_time": "How long a need lasts. (no placeholders)",
    "need_ask_or_learn": "Said after that when changing one. (no placeholders)",
    "need_ask_name": "A need's new name. (no placeholders)",
    "need_ask_more": "After each need, when making an animal. (no placeholders)",
    "edit_menu_part": "After picking one part of the menu. {options}.",
    "word_or": "Before the last of several choices. (no placeholders)",
    "need_called_fuss": "What petting is called in a list of needs, whatever the animal's own word for doing it.",
    "need_phrase_low": "How an animal is when a need is low and its file has no words for it. {need} = the need.",
    "need_phrase_empty": "...and when it has run out. {need} = the need.",
    "needs_room_none": "Bare 'needs' when nothing in the room wants anything.",
    "needs_nowhere": "'needs' out in the park, where there is no room to answer about.",
    "needs_species": "'needs <an animal>' -- what that KIND needs looking after, from its needs.txt.",
    "needs_species_none": "...and when that species' needs.txt is empty, which is a real choice: fish ship with none.",
    "make_species_named_lead": "When you name the animal in the same breath as asking for it -- 'invent an owl'. {a} is 'A' or 'An', worked out from the name; it said 'A owl!' until 2026-08-22.",
    "here_entered_area": "When you walk to an AREA rather than a room -- 'go to the aviaries'. The park picks the room in that area worth arriving in (an occupied one over an empty one) and says which. {area} = the area you asked for, {room_name} = where you ended up.",
    "here_area_all_empty": "You asked for an area whose rooms are all empty. Not a menu and not a refusal -- every room is still named and still reachable, you just weren't walked into one at random. {area} = the area, {rooms} = its rooms.",
    "ambiguous_count": "Added to a 'which one did you mean?' when more matched than were read out -- so the question stays a question and you also learn the fragment was too short. {count} is how many matched, {word} is what you typed.",
    "away_header": "(no placeholders)",
    "away_births": "{n} = how many; {word} = was/were; {names} = the babies",
    "pair_formed_offline_one": "{cat_a_name}, {cat_b_name}, {room_name}",
    "pair_formed_offline_many": "{pair_descriptions}",
    "expecting_on_launch_summary": "{parts}",
    "auto_breed_conceived_one": "{room_name}, {litter_label}, {species_word_plural}, {gestation}",
    "auto_breed_conceived_many": "{summary}",
    "expecting_no_room_one":
        "{who} = the expecting pair's names; {room_name} = where they are; "
        "{species_word} = their species; {litter_label} = 'litter'/'clutch'/"
        "etc; {gestation} = ', arriving in <time>' or empty if unknown",
    "expecting_no_room_many": "{summary} = the pairs affected, tallied",
    "den_young_to_wild_one": "{name}, {species_word}, grew up, to the wild",
    "den_young_to_wild_many": "grown young to the wild, {names}",
    "den_young_to_village_one": "{name}, {species_word}, grew up, {village_name}",
    "den_young_to_village_many": "grown young to {village_name}, {names}",
    "den_young_ready_one": "{name}, {species_word}, grown, ready to leave {den_name}",
    "den_young_ready_many": "grown young ready to leave {den_name}, {names}",
    "meter_low_one": "{meter}, {room_name}",
    "meter_low_many": "{summary}",
    "meter_low_returning_one": "{meter}, {room_name}",
    "meter_low_returning_many": "{summary}",
    "meter_refilled": "{meter}, {place}",
    "meters_all_refilled": "{room_name}",
    "pet_with_response": "{response}, {affection_pct}",
    "pet_no_response": "{care}, {name}, {affection_pct}",
    "pet_everyone_done":
        "{room_name}, {lead} - 'refilled all care meters; ' or nothing, "
        "{reactions} - how the animals responded",
    "pet_everyone_empty": "{room_name}",
    "pet_den_done": "{n}, {den_name}, {s}",
    "pet_den_empty": "{den_name}",
    "select_creature": "(no placeholders)",
    "select_species": "{species_label}",
    "creature_moved": "{name}, {room_name}",
    "build_no_type": "(no placeholders)",
    "build_failed_missing": "{kind_phrase}, {reason}, {recipe}",
    "build_failed": "{type_name}",
    "build_success": "{room_name}, {kind_phrase}, {slots}, {species}",
    "breed_no_pairs": "(no placeholders)",
    "breed_all_young": "(no placeholders)",
    "breed_all_old": "(no placeholders)",
    "breed_group_from_park":
        "{label} = the group asked for; {rooms} = the rooms they are actually in",
    "breed_still_bonding": "{cat_a_name}, {cat_b_name}, {remaining}",
    "breed_still_growing": "{cat_a_name}, {cat_b_name}, {remaining}",
    "breed_all_resting_one": "{pair_id}, {litter_label}, {remaining}",
    "breed_all_resting_many": "(no placeholders)",
    "breed_low_care": "(no placeholders)",
    "breed_no_litter": "(no placeholders)",
    "breed_all_still_bonding": "(no placeholders)",
    "breed_all_still_growing": "(no placeholders)",
    "breed_failed_here": "{reason} - why the engine refused, in its own words",
    "build_no_such_type": "{token}, {types}",
    "convert_no_such_type": "{token}, {types}",
    "convert_already": "{room_name}, {kind_phrase} - 'an indoor', 'a glade'",
    "convert_no_species_left": "{room_name}, {kind}",
    "convert_failed": "{room_name}, {reason}",
    "convert_moved_out": "{names} - who had to leave",
    "room_is_full_build_another": "{room_name}, {slots}",
    "expand_already_that_big": "{room_name}, {count}",
    "room_can_house":
        "{room_name}, {species}, {count}, {s} - 's' unless there is one, "
        "{one} - a species to suggest",
    "room_takes_nobody": "{room_name}, {kind}",
    "room_types_build_hint": "(no placeholders)",
    "creature_renamed": "{old_name}, {new_name}",
    "creature_renamed_saved": "{old_name}, {new_name}, {sex_word}, {species_word}",
    "creature_to_village": "{name}, {village_name}",
    "creature_came_home": "{name}, {room_name}",
    "creature_settled_one": "{name}",
    "creature_settled_many": "{names}",
    "creature_settled_offline_one": "{name}",
    "creature_settled_offline_many": "{names}",
    "wild_emigration_one": "{name}",
    "wild_emigration_many": "{names}",
    "sanctuary_arrival_one": "{name}, {village_name}",
    "sanctuary_arrival_many": "{names}, {village_name}",
    "village_villagers_added": "{count}, {species_word}, {names}, {village_name}",
    "village_renamed": "{old_name}, {new_name}, {word} - 'village' or 'den'",
    "elders_produced": "{summary}",
    "elders_produced_offline": "{summary}",
    "room_edit_renamed": "{old_name}, {new_name}",
    "room_edit_type_changed": "{room_name}, {kind_phrase}",
    "room_edit_allowed_changed": "(no placeholders)",
    "room_edit_creatures_moved": "{names}",
    "room_edit_species_kept":
        "{names} = the animals that stayed on the list; {room} = the room "
        "type's name",
    "birth_kept_in_room": "{names}, {room_name}",
    "birth_spilled_full": "{names}, {room_name}, {primary_name}",
    "birth_spilled_denies": "{names}, {room_name}, {primary_name}, {species_word}",
    "birth_to_den": "{names}, {den_name}",
    "birth_to_village_no_space": "{names}, {species_word}",
    "birth_to_village_no_room": "{names}, {species_word}",
    "slot_added_commons": "{room_name}, {total}, {used}",
    "expand_ran_short": "{n} = how many slots it managed before running out",
    "expand_all_done":
        "{n} = how many rooms grew; {s} = the plural s; "
        "{rooms} = their names, comma-and joined",
    "expand_all_stopped": "{why} = the reply from the room it stopped at",
    "expand_all_no_such_kind": "{token} = the kind word you typed",
    "expand_all_none_of_kind": "{kind} = the kind of room you asked for",
    "expand_not_enough_commons":
        "{room} = the room; {cost} = commons needed; {alt} = the other ways to "
        "pay, may be empty",
    "expand_pay_another_way": "{options} = treasure/object counts; {room} = the room",
    "expand_no_collectibles": "{label} = 'treasure' or 'object'",
    "expand_which_collectible": "{typed} = what they typed; {options} = the matches",
    "expand_no_such_collectible":
        "{typed} = what they typed; {options} = what they actually hold",
    "expand_collectible_gone": "{label} = treasure/object; {name} = its name",
    "slot_added_collectibles":
        "{n} = how many slots; {room_name} = the room; {total} = its new size; "
        "{label} = treasure/object; {names} = what was spent; {short} = a note "
        "if they ran out, may be empty",
    "expand_collectibles_ran_out": "{label} = treasure/object; {n} = how many were spent",
    "expand_already_big_enough": "{room} = the room; {n} = how many it holds",
    "slot_added_treasure": "{room_name}, {total}, {treasure_name}",
    "slot_added_object": "{room_name}, {total}, {object_name}",
    "species_added": "(no placeholders)",
    "species_added_with_seed": "{plural}",
    "species_pair_welcomed_to_room": "{plural}, {room_name}",
    "species_saved": "(no placeholders)",
    "species_deleted": "(no placeholders)",
    "species_deleted_with_purge": "{name}, {n}",
    "room_type_added": "{kind}, {species}, {kind_lower}",
    "room_type_saved": "(no placeholders)",
    "room_type_deleted": "(no placeholders)",
    "room_type_deleted_with_purge": "{n}",
    "settings_saved": "(no placeholders)",
    "announcements_saved": "(no placeholders)",
    "ambient_moment": "{moment}",
    "ambient_on": "(no placeholders)",
    "ambient_off": "(no placeholders)",
}


def _read_lines_file(path):
    """{name: wording} from a 'name: wording' file; {} when there isn't one."""
    out = {}
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return out
    for line in raw.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, _, template = line.partition(":")
        key = key.strip()
        if key and " " not in key:
            out[key] = _unflatten_template(template.strip())
    return out


def own_announcements(text_dir):
    """The lines in announcements.txt that are the keeper's own wording.

    A file from before 22 Dec 2026 is a full copy of what the game said then,
    with announcements_baseline.txt beside it recording that. A line that still
    says what the game says, or said, is the game's; only a line that differs
    from both is theirs."""
    theirs = _read_lines_file(text_dir / "announcements.txt")
    once_ours = _read_lines_file(text_dir / "announcements_baseline.txt")
    # (Compared without the spaces at either end: a line loses those on its way
    # through a file, and that isn't a rewording.)
    ours = {key: said.strip() for key, said in DEFAULT_ANNOUNCEMENTS.items()}
    return {key: said for key, said in theirs.items()
            if said != ours.get(key) and said != once_ours.get(key)}


def load_announcements(text_dir):
    """What the park says, with the keeper's own lines over it. Makes the file
    for their lines, empty, if there isn't one; never writes to it otherwise."""
    # In place, never rebound: the engine and the text layer share this dict.
    ANNOUNCEMENTS.clear()
    ANNOUNCEMENTS.update(DEFAULT_ANNOUNCEMENTS)
    path = text_dir / "announcements.txt"
    try:
        if not path.exists():
            text_dir.mkdir(parents=True, exist_ok=True)
            path.write_text(_OWN_LINES_HEADER, encoding="utf-8")
    except OSError:
        pass
    ANNOUNCEMENTS.update(own_announcements(text_dir))
