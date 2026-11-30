@echo off
REM Runs HandScript straight from source (installs dependencies on first run)
cd /d "%~dp0"
if not exist .venv ( python -m venv .venv && .venv\Scripts\pip install -r requirements.txt )
.venv\Scripts\pythonw run.py
