@echo off
setlocal
cd /d "%~dp0..\host"
python -m envlab_host.cli lab-check --out "%~dp0auto-acceptance.md"
if errorlevel 1 pause
