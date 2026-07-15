@echo off
REM ============================================================
REM  JOIN a shared park that host.bat is already running.
REM  Double-click, type the SAME password host.bat is using,
REM  and your name. Opens the play console connected to it.
REM
REM  (Sound edits need a fresh join -- just close and re-run.)
REM ============================================================
cd /d "%~dp0"
set /p PW=Server password (same as host.bat):
set /p NM=Your name:
python tff_console.pyw --server http://127.0.0.1:8765 --password "%PW%" --name "%NM%"
if errorlevel 1 pause
