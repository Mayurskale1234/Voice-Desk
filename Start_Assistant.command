#!/bin/bash
# Double-click on macOS to start Voice Desk. Uses .venv if present, else python3.
cd "$(dirname "$0")" || exit 1
if [ -x .venv/bin/python ]; then exec .venv/bin/python app.py; fi
exec python3 app.py
