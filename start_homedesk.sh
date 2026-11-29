#!/usr/bin/env bash
# Lancement sous macOS / Linux
set -e
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/python -m pip install --disable-pip-version-check -q -r requirements.txt
[ -f config.json ] || cp config.example.json config.json
exec .venv/bin/python -m homedesk "$@"
