@echo off
REM ============================================================
REM  HOST the shared park (the living, multiplayer world).
REM  Double-click this, type a password, and LEAVE THIS WINDOW
REM  OPEN -- it IS the server. Close it to stop the world.
REM
REM  The heartbeat keeps the park alive (breeding, growing,
REM  the den) even while you're not playing. Kins and friends
REM  join with join.bat using the SAME password.
REM
REM  Restart this window (close it, run it again) to pick up
REM  a code fix -- the running server holds old code until you do.
REM ============================================================
cd /d "%~dp0"
set /p PW=Choose a password for your park (any word):
python tff_server.py "user_data\server_park.json" --password "%PW%" --port 8765
pause
