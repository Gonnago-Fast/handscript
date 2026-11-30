#!/usr/bin/env bash
# Runs HandScript straight from source (installs dependencies on first run)
cd "$(dirname "$0")"
[ -d .venv ] || { python3 -m venv .venv && .venv/bin/pip install -r requirements.txt; }
exec .venv/bin/python run.py "$@"
