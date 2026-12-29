"""Who can come into a shared park, and what each of them may do.

The keeper, 29 Dec 2026: "make it so i can fix it without you?" So all of it is
typed in the game by the owner -- let somebody in, change a password, say what
they may do -- with no file to edit and nothing to restart. `help people`.

WHO IS THE OWNER. Whoever opens the park from the launcher: the launcher hands
its own window a key nobody else has, made fresh each time, so there's nothing
to remember. From anywhere else, the owner's own password ("new password for
me"). The name alone is never enough, and neither is the shared password.

THE SHARED PASSWORD is the one everybody used before this. It goes on working
until the owner turns it off, but never as the owner, and not as somebody who
has already come in with a password of their own.

WHERE IT'S KEPT. Beside the park and not inside it, so putting an old copy of
the park back doesn't bring old passwords back with it. A password is made here,
never chosen, so it's too long to guess; only its fingerprint is kept, which is
why it's told once.
"""

import hashlib
import hmac
import json
import os
import re
import secrets
import time

import tff_play_core
from tff_play_core import _join_readable, _say

# What somebody may do, and whether they may until the owner says otherwise.
# Everything else in the game is open to anybody who can come in.
POWERS = {
    "animals": ("change animals", True),
    "rooms": ("remove rooms", False),
    "settings": ("change settings", False),
    "park": ("replace the park", False),
}

# `not` at the end of a name's sentence: 'Quill can't change animals'.
_CAN = r"(?P<who>.+?) (?P<can>can(?: ?not|'?t|\u2019t)?) "
SAID = (
    ("list", r"who can come in|who may come in|passwords|who has a password"),
    ("stop", r"(?P<who>.+?) (?:can ?not|can'?t|can\u2019t) come in|"
             r"(?:don't|dont) let (?P<whom>.+?) (?:come )?in"),
    ("let", r"let (?P<who>.+?) (?:come )?in|(?P<whom>.+?) can come in"),
    ("new", r"(?:a )?new password for (?P<who>.+)"),
    ("shared", r"turn (?:the )?(?:shared|old) password (?P<on>on|off)|"
               r"turn (?P<on2>on|off) (?:the )?(?:shared|old) password"),
    ("may", _CAN + "(?P<what>%s)" % "|".join(p[0] for p in POWERS.values())),
)


def _path(save_path):
    return str(save_path) + ".people.json"


def load(save_path):
    """{"owner": name, "shared": True, "people": {name: {...}}}. The spare is
    read if the first can't be, and a park with neither is one where nobody has
    been let in by name yet."""
    for path in (_path(save_path), _path(save_path) + ".bak"):
        try:
            with open(path, encoding="utf-8") as f:
                kept = json.load(f)
            return dict({"owner": "", "shared": True, "people": {}}, **kept)
        except (OSError, ValueError, TypeError):
            continue
    return {"owner": "", "shared": True, "people": {}}


def _save(save_path, kept):
    """Written whole and flushed before it takes the old one's place, and then
    the spare the same way: a power cut can only ever spoil one of them."""
    for path in (_path(save_path), _path(save_path) + ".bak"):
        with open(path + ".new", "w", encoding="utf-8") as f:
            json.dump(kept, f, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(path + ".new", path)


def _print(password):
    """A password's fingerprint. Spaces, capitals and hyphens don't matter, for
    anybody typing one they've been read."""
    return hashlib.sha256(("time for family:" + re.sub(
        r"[\W_]+", "", (password or "").lower())).encode("utf-8")).hexdigest()


def _new_password():
    """Sayable, and too many to try: 'kivo-tuna-meso-rapi-dolu'."""
    return "-".join("".join(secrets.choice("bdfghjklmnprstvz")
                            + secrets.choice("aeiou") for _ in range(2))
                    for _ in range(5))


def _named(kept, name):
    """The name as it's written on the list, or None."""
    low = " ".join((name or "").lower().split())
    return next((n for n in kept["people"] if n.lower() == low), None)


def come_in(save_path, password, shared, owner_key="", name=None):
    """Who is at the door: {"name", "owner", "may"}, or None to turn them away.

    `name` is who they SAY they are, or None when nothing asks (reading the
    feed). Somebody with their own password is who that password says."""
    kept, given = load(save_path), password or ""
    if owner_key and hmac.compare_digest(given.encode("utf-8"),
                                         owner_key.encode("utf-8")):
        return {"name": name or kept["owner"], "owner": True, "may": set(POWERS)}
    print_ = _print(given)
    for known, them in kept["people"].items():
        if them.get("password") and hmac.compare_digest(them["password"], print_):
            if not them.get("used"):
                them["used"] = True
                _save(save_path, kept)
            owner = known == kept["owner"]
            return {"name": name if (name or "").lower() == known.lower() else known,
                    "owner": owner,
                    "may": set(POWERS) if owner else {
                        p for p, (_s, usual) in POWERS.items()
                        if them.get("may", {}).get(p, usual)}}
    if not shared or not kept["shared"] or not hmac.compare_digest(
            given.encode("utf-8"), shared.encode("utf-8")):
        return None
    them = kept["people"].get(_named(kept, name), {})
    if name and (name.strip().lower() == kept["owner"].lower()
                 or them.get("used") or them.get("out")):
        return None
    return {"name": name or "", "owner": False, "may": {
        p for p, (_s, usual) in POWERS.items()
        if them.get("may", {}).get(p, usual)}}


def owned_by(save_path, name):
    """The one opening the park from the launcher is its owner. Whoever else was
    on the list by that name comes off it: their password isn't the owner's."""
    kept = load(save_path)
    if kept["owner"] != name:
        them = kept["people"].get(kept["owner"])
        kept.update(owner=name, people=dict(
            {n: p for n, p in kept["people"].items() if n.lower() not in (
                name.lower(), kept["owner"].lower())},
            **({name: them} if them else {})))
        _save(save_path, kept)


def make_owner(save_path, name):
    """For a park with no launcher window, on a server somewhere: `name` owns
    it. Their new password, if they haven't one yet, or "" ."""
    owned_by(save_path, name)
    kept, password = load(save_path), _new_password()
    if kept["people"].get(name, {}).get("password"):
        return ""
    kept["people"][name] = {"password": _print(password)}
    _save(save_path, kept)
    return password


# {who's knocking: {a wrong password's fingerprint: when}}. Kept in memory only.
_WRONG = {}
_TOO_MANY, _FOR_SECONDS = 10, 600


def guessing(address, password=None):
    """Whether somebody at `address` has tried ten DIFFERENT wrong passwords in
    ten minutes. The same wrong one over and over is a kin whose password has
    changed, not a guesser, and mustn't lock out the house it lives in."""
    now = time.time()
    for at in list(_WRONG):
        _WRONG[at] = {p: t for p, t in _WRONG[at].items() if now - t < _FOR_SECONDS}
        if not _WRONG[at]:
            del _WRONG[at]
    if password is not None:
        _WRONG.setdefault(address, {})[_print(password)] = now
    return len(_WRONG.get(address, ())) >= _TOO_MANY


def _who_said(kept):
    """One line for each person: whether they've a password, what they may do."""
    rows = [_say("people_owner", "{name}: the owner. You can do everything.",
                 name=kept["owner"] or "You")]
    for name, them in sorted(kept["people"].items()):
        if name == kept["owner"]:
            continue
        may = [said for p, (said, usual) in POWERS.items()
               if them.get("may", {}).get(p, usual)]
        rows.append(
            _say("people_out", "{name}: can't come in.", name=name)
            if them.get("out") else
            _say("people_row", "{name}: can come in{and_may}.{waiting}", name=name,
                 and_may=_say("people_may", ", and can {what}",
                              what=_join_readable(may)) if may else "",
                 waiting="" if them.get("used") else _say(
                     "people_waiting", " Hasn't used their own password yet.")))
    rows.append(_say("people_shared_on", "The shared password still works, for "
                     "anybody who has it. Say 'turn the shared password off' "
                     "when everybody has their own.") if kept["shared"] else
                _say("people_shared_off", "The shared password is off."))
    return "\n".join(rows)


def handle(save_path, who, owner, text):
    """The owner's word about who may come in, or None when it's about something
    else. Answered to them alone: a password never goes in the feed."""
    line = " ".join((text or "").split()).strip(" .!?")
    does, said = next(((d, m) for d, p in SAID
                       for m in [re.fullmatch(p, line, re.I)] if m), (None, None))
    if said is None:
        return None
    kept, got = load(save_path), said.groupdict()
    kept["owner"] = kept["owner"] or (who if owner else "")
    name = got.get("who") or got.get("whom") or ""
    if re.fullmatch(r"me|myself|i", name, re.I):
        name = who
    known = _named(kept, name)
    if does == "may" and not known:
        return None                 # 'the cats can change animals' is nobody
    if not owner:
        return _say("people_owner_only", "Only {owner} can do that, because "
                    "it's about who can come in.",
                    owner=kept["owner"] or "the owner")
    if does == "list":
        return _who_said(kept)
    if does == "shared":
        kept["shared"] = (got["on"] or got["on2"]).lower() == "on"
        _save(save_path, kept)
        return _who_said(kept)
    name = known or name
    them = kept["people"].setdefault(name, {})
    if name.lower() == kept["owner"].lower() and does in ("stop", "may"):
        return _say("people_is_you", "That's you. You can always come in, and do "
                    "everything.")
    if does == "stop":
        them.update(out=True, password="")
        _save(save_path, kept)
        return _say("people_stopped", "{name} can't come in any more. If you "
                    "change your mind, say 'let {name} in'.", name=name) + (
                        "" if not kept["shared"] else " " + _say(
                            "people_stopped_shared", "The shared password still "
                            "works, though, so they could come in with that under "
                            "another name. To stop that, say 'turn the shared "
                            "password off'."))
    if does == "may":
        power = next(p for p, (s, _u) in POWERS.items()
                     if s == got["what"].lower())
        yes = got["can"].lower() == "can"
        them.setdefault("may", {})[power] = yes
        _save(save_path, kept)
        return _say("people_now_can", "{name} can {what} now.", name=name,
                    what=got["what"].lower()) if yes else _say(
            "people_now_cannot", "{name} can't {what} now.", name=name,
            what=got["what"].lower())
    if does == "let" and them.get("password"):
        return _say("people_already", "{name} can come in already. If the password "
                    "is lost, say 'new password for {name}'.", name=name)
    password = _new_password()
    them.update(password=_print(password), used=False, out=False)
    _save(save_path, kept)
    return _say(
        "people_password", "This is {name}'s password:\n{password}\nI'll only say "
        "it once, so put it where it's needed now. For one of your kin, that's "
        "the password box in their park settings. If it's yours, close the "
        "game and come in again with it. If it's lost, say 'new "
        "password for {name}'.", name=name, password=password)


def turn(may):
    """What the one whose turn it is may do. None: everything (playing alone)."""
    tff_play_core.NOT_THEIRS[:] = [] if may is None else [
        p for p in POWERS if p not in may]
