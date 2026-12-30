"""What the game says about ITSELF rather than about the park: reporting a
problem, and getting a newer version. tff_announcements takes these in with all
the others, so a keeper can put its own wording over any of them the same way.
"""

LINES = {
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
    "update_there":
        "There's a newer Time for Family: {new}. You have {old}. To get it, "
        "type update, or press the Update button.",
    "update_none":
        "You have the newest Time for Family, {old}.",
    "update_ask":
        "Time for Family {new} is out, and you have {old}. Get it now? The game "
        "will close and open again by itself, and your parks stay as they are.",
    "update_ask_page":
        "Time for Family {new} is out, and you have {old}. Open the page to get "
        "it from?",
    "update_not_now":
        "All right, not now.",
    "update_getting":
        "Getting Time for Family {new}. This can take a minute.",
    "update_closing":
        "Got it. The game will close now, and open again by itself when it's "
        "ready.",
    "update_page":
        "I've opened the page. Put the new one in over this one: your parks stay "
        "as they are.",
    "update_failed":
        "I couldn't get it just now. Nothing has changed, and you can carry on "
        "playing. Try update again later.",
    "update_off":
        "I won't look for newer versions by myself. Typing update still does. "
        "To have me look again, type update on.",
    "update_on":
        "I'll look for a newer version each time you open the game.",
}

# Which {placeholders} each one takes.
DOCS = dict.fromkeys(LINES, "(no placeholders)")
DOCS.update({
    "report_show": "{report}",
    "update_there": "{new}, {old}",
    "update_none": "{old}",
    "update_getting": "{new}",
    "update_ask": "{new}, {old}",
    "update_ask_page": "{new}, {old}",
})
