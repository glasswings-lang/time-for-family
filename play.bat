@echo off
REM ============================================================
REM  Play Time for Family SOLO -- no server, no password.
REM  Just double-click this file.
REM
REM  This is the simple way: the game runs right here, so any
REM  code fix takes effect the moment you relaunch -- there is
REM  NO server to restart. Use this unless you want kins or
REM  friends in the same park at once.
REM ============================================================
cd /d "%~dp0"
python tff_console.pyw "user_data\server_park.json"
if errorlevel 1 pause
