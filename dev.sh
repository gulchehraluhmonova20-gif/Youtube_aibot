#!/usr/bin/env bash
# Lokal test: DEV_MODE=1 va alohida baza bilan.
# Brauzerda ochish: http://localhost:8080/?dev=1
set -euo pipefail
cd "$(dirname "$0")"
export DEV_MODE=1
export DB_PATH="${DB_PATH:-data/dev.db}"
exec .venv/bin/python main.py
