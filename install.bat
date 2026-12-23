@echo off
rem Ashoka-10 Engine (A10) installer for Windows cmd / double-click.
rem Runs install.ps1 next to this file; if it is missing, downloads it.
setlocal
cd /d "%~dp0"
if exist install.ps1 (
  powershell -NoProfile -ExecutionPolicy Bypass -File install.ps1
) else (
  powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://raw.githubusercontent.com/somil20yadav-debug/ashoka-10-engine/main/install.ps1 | iex"
)
pause
