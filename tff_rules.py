"""One reader for every rule file in the park.

Step one of the "one reader, three tables" plan. It is deliberately the least
exciting step: nothing new becomes possible the day it lands except `check my
rules`. What it does is stop the same parser being written a third time.

**Why this exists.** Two rule families have moved out of code -- a species'
needs (`needs.txt`) and who counts as family (`family.txt`) -- and each arrived
with its own private reader:

    _parse_needs_text     tff_engine.py       70 lines
    _parse_family_text    tff_play_core.py    59 lines

They are the same parser. Both skip `#` comments, both split on blank lines,
both take the first line of a block as a name, both read `label: value` lines
under it, both normalise the label and look it up in a field-word map, both
drop a block they cannot make sense of. The only real difference is what the
values MEAN afterwards. Four more rule families are queued behind these two, so
on the old habit that is four more copies -- about 165 lines of plumbing each,
and four more formats for a keeper to learn separately.

The keeper, 2026-08-24, on why that is the wrong direction:

    "I need as much of this game as possible to live outside of code so that I
     can do things like add needs and add relationships and preferably even add
     new mechanics... I think we've leaned way too hard on Python."

and, the morning after, on what would actually be enough:

    "if I can't completely non-code-ify this thing, that's *fine*... But at the
     very least it needs to be not a spralling mess"

The sprawl IS the duplication. This module is the answer to the second quote
rather than the first.

**What it does and does not do.** It reads the SHAPE of a rule file and hands
back plain blocks. It does not know what a need is, what a relation is, or what
any value means -- the caller does that, because that part genuinely differs
and pretending otherwise is how a general mechanism turns back into N special
cases wearing a coat.

**It is pure.** No filesystem, no engine import, no park_words lookup: the
caller passes the field map in. That keeps it sandbox-safe by construction --
importing this module cannot touch anybody's user_data, which is the rule
CLAUDE.md is most emphatic about after a session seeded a real park by typing
`python -c "import tff_play"`.

**The file shape**, which is the one every rule file in the park already uses:

    # comments start with a hash and are ignored anywhere

    Grooming
    you say: brush
    runs out after: 12 hours


    Sunning
    you say: sun
    runs out after: 2 days

A name on its own line, then `label: value` lines under it, blocks separated by
one or more blank lines. TWO blank lines is what every shipped file writes and
what the headers ask for -- NVDA runs single-spaced blocks together -- but one
is accepted, because a hand-edit that loses a blank line should not lose a
need.
"""

import difflib
import re

__all__ = ["Block", "Problem", "read_blocks", "problems", "block_key",
           "normalise_label", "ladder_key"]


class Block(object):
    """One entry out of a rule file: its name, its labelled lines, and where
    it was, so a complaint can say which one it means.

    `lines` is keyed by FIELD (what the label resolved to), not by the words
    the person typed -- so a park writing `celui-ci:` and a park writing
    `this one:` hand back the same block.

    `unknown` keeps the labels that resolved to nothing, in the order they were
    typed. The reader does not treat them as an error, because an unknown label
    has always been skipped rather than guessed at; `problems()` is what turns
    them into something a person can hear.
    """

    __slots__ = ("name", "lines", "unknown", "line_no")

    def __init__(self, name, lines, unknown, line_no):
        self.name = name
        self.lines = lines
        self.unknown = unknown
        self.line_no = line_no

    def get(self, field, default=None):
        return self.lines.get(field, default)

    def __repr__(self):                     # pragma: no cover - debugging only
        return "Block(%r, %r, line %d)" % (self.name, self.lines, self.line_no)


class Problem(object):
    """Something wrong with a rule file, in words a person can be read aloud.

    `message` says what is wrong, `suggestion` says what to do about it, and
    `line_no` says where. There is no severity: every problem here is a line
    the park could not use, which is the only kind worth telling somebody who
    cannot see the file.
    """

    __slots__ = ("message", "suggestion", "line_no", "name")

    def __init__(self, message, suggestion="", line_no=0, name=""):
        self.message = message
        self.suggestion = suggestion
        self.line_no = line_no
        self.name = name

    def __repr__(self):                     # pragma: no cover - debugging only
        return "Problem(%r, line %d)" % (self.message, self.line_no)


def normalise_label(text):
    """A label the way the field map holds it: lowercase, single-spaced.

    Exactly what both hand-written parsers did, kept in one place so the two
    cannot drift apart on something as small as a double space.
    """
    return " ".join((text or "").strip().lower().split())


def block_key(name):
    """A stable key for a block's name -- lowercase, non-letters to
    underscores.

    `_parse_needs_text` made these for needs; `_parse_family_text` used a plain
    lowercase name for relations. The needs form is the stricter of the two and
    is what a key is FOR (something to compare that survives rewording), so it
    is the one kept. A caller that wants the plain lowercase name still has
    `block.name`.
    """
    return re.sub(r"[^a-z0-9_]+", "_", (name or "").lower()).strip("_")


def read_blocks(text, fields=None, repeatable=()):
    """Read a rule file into Blocks. `fields` maps a typed label to a field
    name, e.g. {"you say": "verb_present", "runs out after": "decay"}.

    `fields=None` means the labels ARE the data -- kept as typed (normalised
    for case and spacing) rather than looked up. A ladder file is like that:
    its lines are `full: 95`, and `full` is a rung name, not a field. Without
    this the ladder file would need a fixed label map naming every rung of
    every ladder, which is the special-case-in-a-coat this module exists to
    avoid.

    Forgiving in the ways a person is careless:

    * `#` comments anywhere, and they do NOT break a block -- a comment between
      two lines of one entry leaves that entry whole;
    * one or more blank lines separate entries;
    * a trailing colon on the NAME is taken off, which is the commonest slip
      when every line below it has one;
    * whitespace and capitals in labels do not matter;
    * a label the map does not know is SKIPPED, not guessed at, and remembered
      in `unknown` so `problems()` can mention it.

    Strict in the one way that matters: nothing here invents a value. A block
    with no usable lines still comes back, with empty `lines`, because only the
    caller knows whether that is fatal for its kind of rule.

    `repeatable` names the fields a person may write MORE THAN ONCE, and those
    come back as a list instead of a string. Added 2026-09-07 for moments,
    where two `when` lines mean both must hold -- Sage's rule that a joining
    word belongs in Python and never in a content file:

        when: sunning is full
        when: someone they know is here

    Without it the second line would silently overwrite the first, which is
    the worst shape a file format can have: you write the rule you meant, the
    park reads half of it, and nothing tells you. Every other caller passes
    nothing and is completely unaffected.
    """
    out = []
    block, start = [], 0

    def flush():
        if not block:
            return
        lines = [(n, ln) for n, ln in block if ln.strip()]
        if not lines:
            return
        name = lines[0][1].strip().rstrip(":").strip()
        if not name:
            return
        got, unknown = {}, []
        for _n, raw in lines[1:]:
            if ":" not in raw:
                continue
            label, _, value = raw.partition(":")
            label = normalise_label(label)
            value = value.strip()
            field = label if fields is None else fields.get(label)
            if not field:
                if label:
                    unknown.append(label)
                continue
            if not value:
                continue
            if field in repeatable:
                got.setdefault(field, []).append(value)
            else:
                got[field] = value
        out.append(Block(name, got, unknown, lines[0][0]))

    for n, line in enumerate((text or "").splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        if not stripped:
            flush()
            block, start = [], 0
        else:
            if not block:
                start = n
            block.append((n, line))
    flush()
    return out


def problems(text, fields, required=(), check_value=None, kind="entry"):
    """Everything wrong with a rule file, as Problems a person can hear.

    This is the half that makes `check my rules` possible, and it is the reason
    step one is worth shipping on its own. Today a duration the parser cannot
    read makes a need VANISH -- `_parse_needs_text` returns early and says
    nothing, anywhere. Somebody who cannot see the file has no way to find out
    that the thing they wrote is not in the game.

    `required`  -- fields an entry must have to be usable at all.
    `check_value` -- optional f(field, value) -> None if fine, else a string
                  saying what is wrong with it. This is where a caller puts the
                  knowledge the reader deliberately does not have: what counts
                  as a duration, which handles exist.
    `kind`      -- the word for one entry, for the sentences ("need",
                  "relation"). Plain, because this is read aloud.
    """
    found = []
    blocks = read_blocks(text, fields)
    if not blocks:
        return [Problem(
            "There are no %ss in this file yet." % kind,
            "Each one is a name on its own line, then its lines under it, "
            "with a blank line between them.", 1)]
    seen = {}
    for b in blocks:
        for label in b.unknown:
            # The CLOSEST few, never the whole list. There are eighteen labels
            # a needs.txt accepts and reading all eighteen aloud after every
            # typo is unusable -- CLAUDE.md's cogacc rule is at most about five
            # things at once, and this is heard rather than skimmed. A typo is
            # nearly always a near-miss, so difflib finds the one they meant.
            near = difflib.get_close_matches(label, sorted(set(fields)),
                                             n=3, cutoff=0.5)
            if not near:
                near = sorted(set(fields))[:3]
            found.append(Problem(
                "In %s, I don't know the line '%s'." % (b.name, label),
                "Did you mean " + _or_list(near) + "?",
                b.line_no, b.name))
        for field in required:
            if not b.get(field):
                found.append(Problem(
                    "%s has no '%s' line, so the park can't use it."
                    % (b.name, _a_label_for(field, fields)),
                    "Add one under the name.", b.line_no, b.name))
        if check_value is not None:
            for field, value in sorted(b.lines.items()):
                why = check_value(field, value)
                if why:
                    found.append(Problem(
                        "In %s, '%s' isn't something I can read: %s"
                        % (b.name, value, why),
                        "", b.line_no, b.name))
        key = block_key(b.name)
        if key in seen:
            found.append(Problem(
                "There are two %ss called '%s'." % (kind, b.name),
                "The park will only use the first. Rename or delete one.",
                b.line_no, b.name))
        seen[key] = True
    return found


def ladder_key(value, floors, fallback=""):
    """Which rung `value` sits on. The one comparison behind every ladder.

    `floors` is an ordered sequence of (floor, key, strict), highest first.
    The first floor reached wins; nothing reaches `fallback`.

    **Strictness is PER RUNG, and that is not over-engineering.** The four
    ladders in the game disagree with each other AND one disagrees with
    itself. Meters, bonds and moods ask `>=` throughout. Both need ladders are
    mostly `>`, except the top of the one you teach, which was written
    `at < 0.66 else learned` -- i.e. `>=`. A single flag per ladder gets 0.66
    wrong for exactly that rung, in silence, for every animal somebody has
    taught something to.

    That was found by comparing all four ladders against their old code at
    every boundary and 200 points besides -- 844 comparisons, one mismatch. A
    handful of sample values would have sailed straight past it.
    """
    for floor, key, strict in floors:
        if (value > floor) if strict else (value >= floor):
            return key
    return fallback


def _or_list(words):
    """'a', 'b' or 'c' -- plain English, because this is read aloud."""
    words = [w for w in words if w]
    if not words:
        return ""
    if len(words) == 1:
        return "'%s'" % words[0]
    return ", ".join("'%s'" % w for w in words[:-1]) + " or '%s'" % words[-1]


def _a_label_for(field, fields):
    """The first label a person could type for this field, for a complaint.

    Reads it back out of their own field map rather than naming the internal
    field, so a park that renamed its labels is told about the label IT uses.
    """
    for label, target in fields.items():
        if target == field:
            return label
    return field
