"""UI smoke: build the launcher window (play.pyw) headlessly.

The game's only window now is the small "how do you want to play?" launcher in
play.pyw. The old multi-panel wxPython GUI -- MainFrame, the Village/room
panels, the species/room-type editor dialogs -- was retired for the text/console
interface. The smoke that tested that old GUI is preserved (it built windows
that no longer exist) at ~/tff_backups/ui_smoke_old-gui-retired.py.

This covers what actually ships: the launcher builds, all three play modes are
present, and switching between them runs the show/hide logic without error --
enough to catch a rename or a wx-construction break before a release.

Run from project root:   python dev/ui_smoke.py
Exit 0 = the launcher window builds clean.
"""

import importlib.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent


def load_launcher():
    sys.path.insert(0, str(ROOT))
    # Never touch the real player's user_data, and never put a window on their
    # desktop -- see dev/_sandbox.py.
    sys.path.insert(0, str(ROOT / "dev"))
    import _sandbox
    _sandbox.install()
    spec = importlib.util.spec_from_file_location(
        "tff_launcher_under_test", ROOT / "play.pyw")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["tff_launcher_under_test"] = mod
    spec.loader.exec_module(mod)
    return mod


def main():
    print("Importing the launcher (play.pyw)...")
    ui = load_launcher()

    import _sandbox
    _sandbox.quiet_windows()
    app = ui.wx.App(False)
    failures = []

    def check(cond, label):
        print(("  PASS  " if cond else "  FAIL  ") + label)
        if not cond:
            failures.append(label)

    dlg = ui.LauncherDialog()
    check(bool(dlg.r_solo and dlg.r_host and dlg.r_join),
          "launcher has all three play-mode radios (solo / host / join)")

    # Select each mode in turn: SetValue fires nothing, so call _on_mode
    # ourselves (its show/hide is what breaks if a field or constant didn't
    # survive an edit), and confirm mode() reports the selected one.
    ok = True
    for radio, want in ((dlg.r_solo, ui.MODE_SOLO),
                        (dlg.r_host, ui.MODE_HOST),
                        (dlg.r_join, ui.MODE_JOIN)):
        radio.SetValue(True)
        dlg._on_mode(None)
        if dlg.mode() != want:
            ok = False
    check(ok, "each mode selects, switches its fields, and reports itself")

    dlg.Destroy()
    app.Destroy()

    if failures:
        print(f"\nUI smoke FAILED -- {len(failures)} check(s): {failures}")
        return 1
    print("\nUI smoke PASSED -- the launcher window builds.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
