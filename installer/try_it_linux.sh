#!/bin/bash
# Play the installed Linux copy, start to finish, with Orca listening:
#
#     bash installer/try_it_linux.sh
#
# Install dist/time-for-family.deb first (or .rpm; or GAME=where/the/folder/is/
# time-for-family for the .tar.gz). Also needs xvfb, xdotool, orca and
# dbus-x11. It all happens on a screen nobody is looking at, in a throwaway home,
# and what's checked is what the player HEARS, not what's drawn: the voice
# Orca talks through is one that writes it all down.
set -u
if [ -z "${INNER:-}" ]; then          # any FAIL below, and this fails too
    INNER=1 bash "$0" 2>&1 | tee /tmp/tried.txt
    ! grep -q "FAIL\|never saw" /tmp/tried.txt; exit
fi
unset XDG_DATA_HOME XDG_CONFIG_HOME       # openSUSE sets them, to the real home
export HOME=$(mktemp -d) GTK_THEME=Adwaita
# Its own, or it talks through whatever voice is already running here.
export XDG_RUNTIME_DIR="$HOME/run"; mkdir -m 700 "$XDG_RUNTIME_DIR"
# Stands where the computer's sound player would, and writes down what it's given.
mkdir "$HOME/bin"
printf '#!/bin/sh\necho "$1" >> "$HOME/played.txt"\n' > "$HOME/bin/pw-play"
chmod +x "$HOME/bin/pw-play"; export PATH="$HOME/bin:$PATH"
# And a voice that writes down what it's asked to say, and is done at once. A
# real one waits for speakers, and on a computer without any it never finishes,
# and Orca waits for it for good, in any window at all (py-spy, 29 Dec 2026).
V="$HOME/.config/speech-dispatcher"; mkdir -p "$V/modules"; touch "$V/modules/written.conf"
printf 'AddModule "written" "%s" "written.conf"\nDefaultModule written\n' "$HOME/bin/written" > "$V/speechd.conf"
cat > "$HOME/bin/written" <<'VOICE'
#!/usr/bin/python3
"""A voice for speech-dispatcher that writes everything down, and is never late."""
import html, os, re, sys
OPENS = {"SPEAK": "202 OK RECEIVING MESSAGE", "CHAR": "202 OK RECEIVING MESSAGE",
         "KEY": "202 OK RECEIVING MESSAGE", "SOUND_ICON": "202 OK RECEIVING MESSAGE",
         "SET": "203 OK RECEIVING SETTINGS", "AUDIO": "207 OK RECEIVING AUDIO SETTINGS",
         "LOGLEVEL": "207 OK RECEIVING LOGLEVEL SETTINGS"}
ENDS = {"SET": "203 OK SETTINGS RECEIVED", "AUDIO": "203 OK AUDIO INITIALIZED",
        "LOGLEVEL": "203 OK LOG LEVEL SET"}
def tell(*lines):
    print(*lines, sep="\n", flush=True)
for line in sys.stdin:
    word = line.strip()
    if word in OPENS:
        tell(OPENS[word])
        said = []
        for more in sys.stdin:
            if more.rstrip("\n") == ".":
                break
            said.append(more)
        if word in ENDS:
            tell(ENDS[word])
            continue
        with open(os.environ["HOME"] + "/spoken.txt", "a", encoding="utf-8") as fh:
            fh.write(html.unescape(re.sub("<[^>]*>", "", "".join(said))).strip() + "\n")
        tell("200 OK SPEAKING", "701 BEGIN", "702 END")
    elif word == "INIT":
        tell("299-It writes things down.", "299 OK LOADED SUCCESSFULLY")
    elif word.startswith("LIST VOICES"):
        tell("200-written\ten\tnone", "200 OK VOICE LIST SENT")
    elif word.startswith("DEBUG"):
        tell("200 OK DEBUGGING ON")
    elif word == "QUIT":
        tell("210 OK QUIT")
        break
VOICE
chmod +x "$HOME/bin/written"
# OLD=1: say it's an Orca from before announcements, on a computer with a new one.
[ -n "${OLD:-}" ] && printf '#!/bin/sh\n[ "$1" = --version ] && { echo "Orca version 43.1"; exit; }\nexec /usr/bin/orca "$@"\n' > "$HOME/bin/orca" && chmod +x "$HOME/bin/orca"
cat > "$HOME/play.sh" <<'IN'
"$(ls /usr/libexec/at-spi-bus-launcher /usr/lib/at-spi-bus-launcher /usr/libexec/at-spi2/at-spi-bus-launcher 2>/dev/null | head -1)" --launch-immediately 2>/dev/null &
orca --replace >/dev/null 2>&1 &
# Slow the first time on a computer. It says "Screen reader on."
for i in $(seq 80); do [ -s "$HOME/spoken.txt" ] && break; sleep .5; done
sleep 1
win() { for i in $(seq 60); do W=$(xdotool search --onlyvisible --name "$1" 2>/dev/null | tail -1); [ -n "$W" ] && return 0; sleep .25; done; echo "never saw: $1"; return 1; }
say() { xdotool type --delay 15 "$1"; xdotool key Return; sleep "${2:-1.5}"; }
${GAME:-time-for-family} 2>"$HOME/one.txt" & 
win "^Time for Family$"; xdotool windowfocus $W; sleep 1
for k in 1 2 3 4; do xdotool key Tab; sleep .4; done
xdotool key alt+p
win "Console"; xdotool windowfocus $W
sleep 3
say "dig 300" 2.5
say "build indoor"
say "adopt cat" 2.5
for k in shift+Tab Tab shift+Tab Tab; do xdotool key $k; sleep 1; done
say "quit" 2
pgrep -f open_game.py >/dev/null && echo "  FAIL  it's still open" || echo "  PASS  it closed"
pkill orca
IN
timeout 150 dbus-run-session -- xvfb-run -a -s "-screen 0 1280x900x24" bash "$HOME/play.sh" 2>&1 | grep -v "dbus-daemon\|SpiReg\|X connection"
pkill -f "$HOME" 2>/dev/null      # the voice outlives everything else
for words in "Park file: text" "Your name: text" "What this mode does" "Play .*button" \
             "Command: text" "empty and waiting" "Dug 300 times" "Built Indoor 1" \
             "a pair of cats" "Transcript: read only text"; do
    grep -q "$words" "$HOME/spoken.txt" && echo "  PASS  heard: $words" \
        || echo "  FAIL  never heard: $words"
done
n=$(grep -c "^Built Indoor 1" "$HOME/spoken.txt")
[ "$n" = 1 ] && echo "  PASS  a reply is said once" || echo "  FAIL  a reply was said $n times"
grep -q "\.wav" "$HOME/played.txt" 2>/dev/null && echo "  PASS  a sound was played" \
    || echo "  FAIL  no sound was played"
P="$HOME/.local/share/time-for-family/server_park.json"
grep -q '"cat"' "$P" && echo "  PASS  the cats are in the park" || echo "  FAIL  no park with cats in it at $P"
grep -v "pixbuf\|^$" "$HOME/one.txt"
[ -n "${SHOW:-}" ] && cut -c1-240 "$HOME/spoken.txt"
rm -rf "$HOME"
