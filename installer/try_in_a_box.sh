#!/bin/sh
# Inside a fresh Linux of some kind: install the copy meant for it, the way a
# person would, and play it with Orca listening. .github/workflows/release.yml
# runs this on each kind.
set -e
. /etc/os-release; echo "== $PRETTY_NAME"
case "$ID" in
debian|ubuntu)
    export DEBIAN_FRONTEND=noninteractive
    apt-get update -q >/dev/null
    apt-get install -yq ./dist/time-for-family.deb xvfb xauth xdotool orca \
        at-spi2-core dbus-x11 procps python3-pyatspi >/tmp/got.txt 2>&1 || { tail -20 /tmp/got.txt; exit 1; }
    # These two put a voice on as well. There are no speakers here, so it never
    # answers, and Orca waits for it for good, in any window at all: caught with
    # py-spy inside speechd's client, 29 Dec 2026. What's checked is what Orca
    # says, not the sound of it, and it says it just the same without.
    mv /usr/bin/speech-dispatcher /usr/bin/speech-dispatcher.off
    GAME=/usr/games/time-for-family ;;
fedora)
    dnf install -yq ./dist/time-for-family.rpm xorg-x11-server-Xvfb xauth xdotool \
        orca at-spi2-core dbus-x11 dbus-daemon procps-ng >/tmp/got.txt 2>&1 || { tail -20 /tmp/got.txt; exit 1; }
    GAME=/usr/bin/time-for-family ;;
opensuse*)
    zypper -nq --no-gpg-checks install --allow-unsigned-rpm ./dist/time-for-family.rpm \
        xvfb-run xorg-x11-server-Xvfb xauth xdotool orca at-spi2-core \
        dbus-1-daemon dbus-1-tools procps >/tmp/got.txt 2>&1 || { tail -20 /tmp/got.txt; exit 1; }
    GAME=/usr/bin/time-for-family ;;
arch)
    tar xzf dist/time-for-family-linux.tar.gz -C /opt
    # First without what it needs: it has to say what to install, and be right.
    said=$(/opt/time-for-family/time-for-family || true)
    pacman -Sy --noconfirm >/dev/null
    need=$(echo "$said" | sed -n 's/.*Arch, Manjaro: *sudo pacman -S //p')
    test -n "$need"
    pacman -Su --noconfirm --needed $need xorg-server-xvfb xorg-xauth xdotool orca \
        at-spi2-core dbus procps-ng which >/tmp/got.txt 2>&1 || { tail -20 /tmp/got.txt; exit 1; }
    GAME=/opt/time-for-family/time-for-family ;;
esac
# As an ordinary person, because nobody plays as root.
useradd -m player
exec su player -s /bin/bash -c "GAME=$GAME bash installer/try_it_linux.sh"
