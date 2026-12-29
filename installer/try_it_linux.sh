#!/bin/bash
# Play the installed Linux copy, start to finish, with Orca listening:
#
#     bash installer/try_it_linux.sh
#
# Install dist/time-for-family.deb first (or .rpm; or GAME=where/the/folder/is/
# time-for-family for the .tar.gz). Also needs xvfb, xdotool, orca and
# dbus-x11. It all happens on a screen nobody is looking at, in a throwaway home,
# and what's checked is what ORCA says, not what's drawn.
set -u
if [ -z "${INNER:-}" ]; then          # any FAIL below, and this fails too
    INNER=1 bash "$0" 2>&1 | tee /tmp/tried.txt
    ! grep -q "FAIL\|never saw" /tmp/tried.txt; exit
fi
unset XDG_DATA_HOME XDG_CONFIG_HOME       # openSUSE sets them, to the real home
export HOME=$(mktemp -d) GTK_THEME=Adwaita
# Stands where the computer's sound player would, and writes down what it's given.
mkdir "$HOME/bin"
printf '#!/bin/sh\necho "$1" >> "$HOME/played.txt"\n' > "$HOME/bin/pw-play"
chmod +x "$HOME/bin/pw-play"; export PATH="$HOME/bin:$PATH"
cat > "$HOME/play.sh" <<'IN'
"$(ls /usr/libexec/at-spi-bus-launcher /usr/lib/at-spi-bus-launcher /usr/libexec/at-spi2/at-spi-bus-launcher 2>/dev/null | head -1)" --launch-immediately 2>/dev/null &
orca --replace --debug --debug-file="$HOME/orca.txt" >/dev/null 2>&1 &
# Slow the first time on a computer: wait until it's writing, then let it settle.
for i in $(seq 60); do [ -s "$HOME/orca.txt" ] && break; sleep .5; done
sleep 5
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
# It writes its log a lump at a time, and the last lump only as it closes.
# Killed too soon, it looks as if it never said a thing.
pkill orca
for i in $(seq 40); do pgrep -x orca >/dev/null || break; sleep .5; done
IN
timeout 150 dbus-run-session -- xvfb-run -a -s "-screen 0 1280x900x24" bash "$HOME/play.sh" 2>&1 | grep -v "dbus-daemon\|SpiReg\|X connection"
# All at the end: Orca writes its log a lump at a time.
for words in "Park file: text" "Your name: text" "What this mode does" "Play button" \
             "Command: text" "empty and waiting" "Dug 300 times" "Built Indoor 1" \
             "a pair of cats" "Transcript: read only text"; do
    grep -q "SPEECH OUTPUT.*$words" "$HOME/orca.txt" && echo "  PASS  Orca said: $words" \
        || echo "  FAIL  Orca never said: $words"
done
grep -q "\.wav" "$HOME/played.txt" 2>/dev/null && echo "  PASS  a sound was played" \
    || echo "  FAIL  no sound was played"
P="$HOME/.local/share/time-for-family/server_park.json"
grep -q '"cat"' "$P" && echo "  PASS  the cats are in the park" || echo "  FAIL  no park with cats in it at $P"
grep -v "pixbuf\|^$" "$HOME/one.txt"
echo "  (Orca wrote $(wc -l < "$HOME/orca.txt") lines, and spoke $(grep -c "SPEECH OUTPUT" "$HOME/orca.txt") times)"
[ -n "${SHOW:-}" ] && grep "SPEECH OUTPUT" "$HOME/orca.txt" | cut -c1-240
rm -rf "$HOME"
