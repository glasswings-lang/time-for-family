@echo off
REM ============================================================
REM  Play Time for Family. Double-click this.
REM
REM  It opens the launcher: pick how you want to play (just me /
REM  host and play / join someone), press Play. Done.
REM
REM  This file is only a fallback for when double-clicking
REM  play.pyw doesn't open it directly -- both do the same thing.
REM
REM  (host.bat and join.bat are gone. They asked for the password
REM  at a black cmd prompt -- miserable with a screen reader --
REM  and hosting meant keeping one window open while running the
REM  other. The launcher does both in one window.)
REM ============================================================
cd /d "%~dp0"
start "" pythonw play.pyw
